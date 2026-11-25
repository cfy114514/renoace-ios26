"""Host checks of Canvas diagnostics, not evidence of GPU or phone execution."""
import ast
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "device/renoace/kernel-builder"
spec = importlib.util.spec_from_file_location("canvas_builder", BUILDER / "build-gpu-userland.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class GPUCanvasTests(unittest.TestCase):
    def test_planar_import_preserves_plane_identity_and_original_buffer_abi(self):
        upstream = ROOT / "references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm"
        with tempfile.TemporaryDirectory() as directory:
            text = builder.prepare_native_frontend(upstream, Path(directory) / "native.mm").read_text()
        self.assertNotIn("!d || plane || IOSurfaceGetPlaneCount(surface)", text)
        self.assertIn("textureOnBuffer(buffer,d,layout.offset,layout.bytes_per_row,true,", text)
        self.assertIn("IOSurfaceGetPlaneCount(surface)?&layout:nullptr", text)
        self.assertIn("nmb_texture_new_on_iosurface_plane(buffer.handle,&descriptor,planar)", text)
        self.assertIn("nmb_texture_new_on_buffer(buffer.handle,&descriptor,offset,row,surface)", text)
        self.assertIn("texture.surfacePlane=plane", text)
        self.assertIn("view.surfacePlane=_surfacePlane", text)
        self.assertIn("- (NSUInteger)iosurfacePlane {return _surfacePlane;}", text)

    @unittest.skipUnless(shutil.which("c++"), "requires host C++ compiler")
    def test_surface_planes_use_separate_pitches_and_reject_invalid_ranges(self):
        text = (BUILDER / "pclm10_metal_source.inc").read_text()
        start = text.index("static bool pclm10_surface_layout(")
        function = text[start:text.index("/* Separate import budget:", start)]
        header = (BUILDER / "pclm10_metal_resolve.h").read_text()
        struct = header[header.index("struct NmbIOSurfacePlane {"):]
        struct = struct[:struct.index("};") + 2]
        source = r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
using NSUInteger=size_t;
struct Plane {size_t width,height,row,offset;};
struct Surface {
 uintptr_t base=0x10000;
 uint32_t format=0x62336138;
 size_t width=732,height=133,row=2944,allocation=507904,count=2;
 Plane planes[2]={{732,133,2944,0},{732,133,768,393216}};
};
using IOSurfaceRef=Surface *;
#define ACCESSOR(name,field) static auto name(Surface *s){return s->field;}
ACCESSOR(IOSurfaceGetPlaneCount,count)
ACCESSOR(IOSurfaceGetAllocSize,allocation)
ACCESSOR(IOSurfaceGetWidth,width)
ACCESSOR(IOSurfaceGetHeight,height)
ACCESSOR(IOSurfaceGetBytesPerRow,row)
ACCESSOR(IOSurfaceGetPixelFormat,format)
static void *IOSurfaceGetBaseAddress(Surface *s){return (void *)s->base;}
static Plane &plane(Surface *s,size_t n){assert(n<s->count && n<2);return s->planes[n];}
static void *IOSurfaceGetBaseAddressOfPlane(Surface *s,size_t n){return (void *)(s->base+plane(s,n).offset);}
static size_t IOSurfaceGetWidthOfPlane(Surface *s,size_t n){return plane(s,n).width;}
static size_t IOSurfaceGetHeightOfPlane(Surface *s,size_t n){return plane(s,n).height;}
static size_t IOSurfaceGetBytesPerRowOfPlane(Surface *s,size_t n){return plane(s,n).row;}
''' + struct + function + r'''
int main(){
 static_assert(sizeof(NmbIOSurfacePlane)==56 && offsetof(NmbIOSurfacePlane,width)==24 &&
               offsetof(NmbIOSurfacePlane,alpha_offset)==40);
 Surface s;size_t offset=99,row=99;
 NmbIOSurfacePlane layout={};
 assert(pclm10_surface_planes(&s,0,732,133,&layout));
 assert(layout.offset==0 && layout.bytes_per_row==2944 && layout.pixel_format==0x62336138 &&
        layout.plane==0 && layout.width==732 && layout.height==133 &&
        layout.alpha_offset==393216 && layout.alpha_bytes_per_row==768);
 assert(pclm10_surface_planes(&s,1,732,133,&layout));
 assert(layout.plane==1 && layout.offset==393216 && layout.bytes_per_row==768 &&
        layout.alpha_bytes_per_row==0);
 // The combined format must never silently lose its alpha plane.
 s.count=1;assert(!pclm10_surface_planes(&s,0,732,133,&layout));s.count=2;
 assert(pclm10_surface_layout(&s,0,732,133,&offset,&row));
 assert(offset==0 && row==2944);
 assert(pclm10_surface_layout(&s,1,732,133,&offset,&row));
 assert(offset==393216 && row==768);
 // Top-level geometry is not a planar texture's stride.
 s.row=3712;assert(pclm10_surface_layout(&s,1,732,133,&offset,&row) && row==768);
 assert(!pclm10_surface_layout(&s,2,732,133,&offset,&row));
 assert(!pclm10_surface_layout(&s,SIZE_MAX,732,133,&offset,&row));
 assert(!pclm10_surface_layout(&s,0,733,133,&offset,&row));
 assert(!pclm10_surface_layout(&s,0,732,134,&offset,&row));
 assert(!pclm10_surface_layout(&s,0,0,133,&offset,&row));
 assert(!pclm10_surface_layout(&s,0,732,0,&offset,&row));
 assert(!pclm10_surface_layout(nullptr,0,732,133,&offset,&row));
 for(int mode=0;mode<6;mode++){
  Surface bad=s;
  if(mode==0)bad.base=0;
  if(mode==1)bad.planes[1].offset=bad.allocation;
  if(mode==2)bad.planes[1].offset=SIZE_MAX; // wraps before the allocation
  if(mode==3)bad.planes[1].row=SIZE_MAX;
  if(mode==4)bad.planes[1].row=0;
  if(mode==5)bad.allocation=393216+768*133-1;
  assert(!pclm10_surface_layout(&bad,1,732,133,&offset,&row));
  assert(!pclm10_surface_planes(&bad,0,732,133,&layout));
 }
 s.count=0;s.width=240;s.height=80;s.row=960;s.allocation=81920;
 assert(pclm10_surface_layout(&s,0,240,80,&offset,&row) && offset==0 && row==960);
 assert(pclm10_surface_planes(&s,0,240,80,&layout) && layout.alpha_bytes_per_row==0);
 assert(!pclm10_surface_layout(&s,1,240,80,&offset,&row));
 // A planar offset need not itself be page aligned.
 s.count=1;s.planes[0]={240,80,960,64};
 assert(pclm10_surface_layout(&s,0,240,80,&offset,&row) && offset==64);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "planes.cc").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "planes.cc"),
                            "-o", str(path / "planes")], check=True)
            subprocess.run([str(path / "planes")], check=True)

    @unittest.skipUnless(shutil.which("rustc"), "requires native Rust compiler")
    def test_planar_bridge_forwards_layout_and_propagates_refusal(self):
        text = (BUILDER / "pclm10_metal_resolve.rs").read_text()
        function = text[text.index('#[repr(C)]\npub struct NmbIOSurfacePlane'): ]
        source = r'''
#![allow(private_interfaces)]
#[derive(Clone,Copy)]
struct NmbTextureDescriptor { format:u64 }
struct IoSurfacePlane { offset:u64, row:u64, planar:bool, facts:Option<metal2vulkan_runtime::IoSurfaceYCbCr> }
impl IoSurfacePlane {
 fn new(offset:u64,row:u64,planar:bool)->Self{Self{offset,row,planar,facts:None}}
 fn with_ycbcr(mut self,facts:metal2vulkan_runtime::IoSurfaceYCbCr)->Self{self.facts=Some(facts);self}
}
mod metal2vulkan_runtime {
 #[derive(Debug,PartialEq)]
 pub struct IoSurfaceYCbCr{pub format:u32,pub plane:u64,pub size:[u64;2],pub offset:u64,pub row:u64}
 impl IoSurfaceYCbCr {
  pub fn new(format:u32,plane:u64,size:[u64;2],offset:u64,row:u64)->Self{Self{format,plane,size,offset,row}}
 }
}
struct Texture { format:u64, plane:IoSurfacePlane }
struct NmbTexture(Texture);
struct Buffer;
struct NmbBuffer(Buffer);
impl Buffer {
 fn new_texture_with_iosurface_plane(&self,d:&NmbTextureDescriptor,p:IoSurfacePlane)->Result<Texture,String>{
  if p.row==0 || ((d.format==550 || d.format==551) && p.facts.is_none()) {
   Err("refused".into())
  } else {Ok(Texture{format:d.format,plane:p})}
 }
}
fn guard<T>(fallback:T,f:impl FnOnce()->Result<T,String>)->T {f().unwrap_or(fallback)}
fn get<T>(p:*const T)->Result<&'static T,String>{unsafe{p.as_ref().ok_or("null".into())}}
fn texture_descriptor(p:*const NmbTextureDescriptor)->Result<NmbTextureDescriptor,String>{Ok(*get(p)?)}
fn e(stage:&str)->impl Fn(String)->String+'_ {move|s|format!("{stage}: {s}")}
fn boxed<T>(v:T)->*mut T {Box::into_raw(Box::new(v))}
''' + function + r'''
fn main(){
 assert_eq!(std::mem::size_of::<NmbIOSurfacePlane>(),56);
 assert_eq!(std::mem::offset_of!(NmbIOSurfacePlane,width),24);
 assert_eq!(std::mem::offset_of!(NmbIOSurfacePlane,alpha_offset),40);
 let mut b=NmbBuffer(Buffer);
 let mut layout=NmbIOSurfacePlane{offset:0,bytes_per_row:2944,pixel_format:0x62336138,
  plane:0,width:732,height:133,alpha_offset:0,alpha_bytes_per_row:0};
 for (format,offset,row) in [(554,0,2944),(10,393216,768),(550,0,2944),(551,0,2944)]{
  let d=NmbTextureDescriptor{format};
  layout.offset=offset;layout.bytes_per_row=row;
  layout.plane=if format==10{1}else{0};
  layout.alpha_offset=393216;layout.alpha_bytes_per_row=if format==550 || format==551{768}else{0};
  let p=nmb_texture_new_on_iosurface_plane(&mut b,&d,&layout);
  assert!(!p.is_null());
  let t=unsafe{Box::from_raw(p)};
  assert_eq!((t.0.format,t.0.plane.offset,t.0.plane.row,t.0.plane.planar),(format,offset,row,true));
  if format==550 || format==551 {
   assert_eq!(t.0.plane.facts,Some(metal2vulkan_runtime::IoSurfaceYCbCr::new(
    0x62336138,0,[732,133],393216,768)));
  } else {assert!(t.0.plane.facts.is_none());}
 }
 layout.alpha_bytes_per_row=0;
 assert!(nmb_texture_new_on_iosurface_plane(&mut b,&NmbTextureDescriptor{format:550},&layout).is_null());
 let d=NmbTextureDescriptor{format:10};
 layout.bytes_per_row=0;
 assert!(nmb_texture_new_on_iosurface_plane(&mut b,&d,&layout).is_null());
 assert!(nmb_texture_new_on_iosurface_plane(std::ptr::null_mut(),&d,&layout).is_null());
 assert!(nmb_texture_new_on_iosurface_plane(&mut b,std::ptr::null(),&layout).is_null());
 assert!(nmb_texture_new_on_iosurface_plane(&mut b,&d,std::ptr::null()).is_null());
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "plane.rs").write_text(source)
            subprocess.run(["rustc", "--edition=2024", str(path / "plane.rs"),
                            "-o", str(path / "plane")], check=True)
            subprocess.run([str(path / "plane")], check=True)

    def test_prepared_trace_keeps_cache_operations_and_records_both_phases(self):
        upstream = ROOT / "references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm"
        original = upstream.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            text = builder.prepare_native_frontend(upstream, Path(directory) / "native.mm").read_text()
        self.assertEqual(upstream.read_bytes(), original)
        # The diagnostic must neither add cache maintenance nor modify the surface seed.
        self.assertEqual(text.count("sys_dcache_flush("), original.count(b"sys_dcache_flush("))
        self.assertNotIn("IOSurfaceLock(", text)
        self.assertNotIn("IOSurfaceUnlock(", text)
        self.assertIn('flushSurfaces(_surfaces,"before",_handle)', text)
        self.assertIn('self.status==MTLCommandBufferStatusCompleted?"completed":"failed"', text)
        for role in ("fragment", "vertex", "compute", "attachment", "blit"):
            self.assertIn('"' + role + '"', text)

    @unittest.skipUnless(shutil.which("c++"), "requires host C++ compiler")
    def test_trace_bounds_budget_and_read_only_samples(self):
        text = (BUILDER / "pclm10_metal_source.inc").read_text()
        begin = text.index("static void pclm10_trace_canvas(")
        end = text.index("\n}\n", begin) + 3
        function = text[begin:end]
        for field in ("descriptor", "surface", "handle"):
            function = function.replace("texture." + field, "texture->" + field)
        source = r'''
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
struct Descriptor {
 uint64_t width,height,type=2,format=80,levels=1,samples=1,usage=5,options=0;
};
struct Surface {
 size_t width,height,row,allocation,planes=0,element=4;
 unsigned id=14,seed=7;
 const void *base;
 unsigned format=0x42475241;
};
using IOSurfaceRef=Surface *;
struct NBTexture {Descriptor descriptor; Surface *surface; void *handle=nullptr;};
static const char *program="com.apple.WebKit.GPU";
static const char *getprogname(){return program;}
#define ACCESSOR(name,field) static auto name(Surface *s){return s->field;}
ACCESSOR(IOSurfaceGetWidth,width)
ACCESSOR(IOSurfaceGetHeight,height)
ACCESSOR(IOSurfaceGetBytesPerRow,row)
ACCESSOR(IOSurfaceGetAllocSize,allocation)
ACCESSOR(IOSurfaceGetPlaneCount,planes)
ACCESSOR(IOSurfaceGetBytesPerElement,element)
ACCESSOR(IOSurfaceGetID,id)
ACCESSOR(IOSurfaceGetSeed,seed)
ACCESSOR(IOSurfaceGetPixelFormat,format)
ACCESSOR(IOSurfaceGetBaseAddress,base)
static std::vector<std::string> rows;
static void sm2_logs(const char *line){rows.emplace_back(line);}
''' + function + r'''
int main(){
 std::vector<uint32_t> storage(480*160,0xff00ffff);
 const auto original=storage;
 Surface s{240,80,960,960*80,0,4,14,7,storage.data()};
 NBTexture t{{240,80},&s};
 pclm10_trace_canvas(&t,"before",nullptr,true);
 assert(rows.back().find("sampled=1 pixel=ff00ffff")!=std::string::npos);
 s.width=t.descriptor.width=480;s.height=t.descriptor.height=160;
 s.row=1920;s.allocation=1920*160;
 pclm10_trace_canvas(&t,"completed",nullptr,true);
 assert(rows.back().find("size=480x160")!=std::string::npos);
 assert(rows.back().find("sampled=1 pixel=ff00ffff")!=std::string::npos);
 pclm10_trace_canvas(&t,"fragment",nullptr,false);
 assert(rows.back().find("sampled=0")!=std::string::npos);
 // Every malformed layout must skip the read, even with an unreadable base.
 s.base=reinterpret_cast<void *>(1);
 for(int mode=0;mode<6;mode++){
  auto valid=s;
  if(mode==0)s.planes=1;
  if(mode==1)s.element=8;
  if(mode==2)s.width=1;
  if(mode==3)s.row=1;
  if(mode==4)s.row=SIZE_MAX;
  if(mode==5)s.allocation=0;
  pclm10_trace_canvas(&t,"before",nullptr,true);
  assert(rows.back().find("sampled=0")!=std::string::npos);
  s=valid;
 }
 s.base=nullptr;pclm10_trace_canvas(&t,"before",nullptr,true);
 assert(rows.back().find("sampled=0")!=std::string::npos);
 t.surface=nullptr;pclm10_trace_canvas(&t,"fragment",nullptr,false);
 assert(rows.back().find("sid=0")!=std::string::npos);
 auto count=rows.size();program="unrelated";
 pclm10_trace_canvas(&t,"before",nullptr,true);assert(rows.size()==count);
 program="backboardd";t.descriptor.width=1;
 pclm10_trace_canvas(&t,"before",nullptr,true);assert(rows.size()==count);
 t.descriptor.width=480;
 for(int i=0;i<120;i++)pclm10_trace_canvas(&t,"fragment",nullptr,false);
 assert(rows.size()==96);
 assert(s.seed==7 && storage==original);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "trace.cc").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "trace.cc"),
                            "-o", str(path / "trace")], check=True)
            subprocess.run([str(path / "trace")], check=True)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_browser_probe_rejects_stale_uploads_missing_draws_and_readbacks(self):
        source = (ROOT / "device/renoace/wifi/browser-probe.c").read_text()
        block = source.split("static const char page[] =", 1)[1].split("\n\nstatic double", 1)[0]
        page = "".join(ast.literal_eval(token) for token in re.findall(r'"(?:[^"\\]|\\.)*"', block))
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        allowed = re.findall(r'"([^"]+)"', source.split(
            "static const char *const events[] = {", 1)[1].split("};", 1)[0])
        # Execute the production JS with controlled failures at the browser API boundaries.
        harness = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const script=SCRIPT;
const allowed=ALLOWED;
function run(fault){
 const events=[], colors={red:[255,0,0,255],lime:[0,255,0,255],cyan:[0,255,255,255]};
 let upload=0,read=0;
 const elements={};
 function canvas(id){
  const c={width:id==='scaled'?480:240,height:id==='scaled'?160:80,
   addEventListener(){},toDataURL(){return 'data:image/png;base64,test';}};
  let fill=[0,0,0,0],copy;
  const ctx={
   fillRect(){fill=colors[this.fillStyle];copy=null;},fillText(){},
   drawImage(src,x,y,w=src.width,h=src.height){
    if(fault==='copy-noop' || (fault==='scale-noop' && w===480))return;
    if(fault==='scale-unscaled' && w===480){w=src.width;h=src.height;}
    copy={ctx:src.getContext('2d'),w,h};
   },
   getImageData(x,y){return {data:copy&&x<copy.w&&y<copy.h?
    copy.ctx.getImageData(2,2).data:[...fill]};}
  };
  c.getContext=kind=>kind==='2d'?ctx:gl;return c;
 }
 let framebuffer=[0,0,0,0],clear,texture,program;
 const gl={
  NO_ERROR:0,VERTEX_SHADER:1,FRAGMENT_SHADER:2,
  getParameter:()=>'',isContextLost:()=>false,getError:()=>0,getContextAttributes:()=>({}),
  createShader:()=>({}),shaderSource(){},compileShader(){},getShaderParameter:()=>true,
  createProgram:()=>({}),attachShader(){},linkProgram(){},getProgramParameter:()=>true,
  useProgram(p){program=p;},createBuffer:()=>({}),bindBuffer(){},bufferData(){},
  getAttribLocation:()=>0,enableVertexAttribArray(){},vertexAttribPointer(){},viewport(){},
  activeTexture(){},createTexture:()=>({}),bindTexture(){},texParameteri(){},
  getUniformLocation:()=>0,uniform1i(){program.textured=true;},
  clearColor(...rgba){clear=rgba.map(x=>x*255);},clear(){framebuffer=[...clear];},
  texImage2D(...args){
   upload++;
   if((fault==='upload-noop'&&upload>1)||(fault==='upload-stale'&&upload===3))return;
   texture=upload===1?Array.from(args.at(-1)):args.at(-1).getContext('2d').getImageData(2,2).data;
  },
  drawArrays(){if(fault!=='draw-noop')framebuffer=program.textured?texture:[0,255,0,255];},
  readPixels(...args){read++;if(!(fault==='read-noop'&&read===3))args.at(-1).set(framebuffer);}
 };
 for(const id of ['c2','scaled','promoted','cg'])elements[id]=canvas(id);
 for(const id of ['status','mirror','box','raf'])elements[id]={style:{}};
 vm.runInNewContext(script,{document:{getElementById:id=>elements[id]},window:{},
  fetch(url){events.push(url);return Promise.resolve();},requestAnimationFrame(){},
  Uint8Array,Float32Array});
 const steps=events.filter(x=>x.startsWith('/step/')).map(x=>x.slice(6));
 for(const step of steps)assert(allowed.includes(step),'server rejects '+step);
 return {events,steps};
}
const good=run('');
for(const name of ['canvas2d','canvas2d-copy','canvas2d-scaled','canvas2d-promoted',
 'webgl','webgl-texel','webgl-canvas','webgl-promoted'])
 assert(good.steps.includes(name+'-ok'),name);
assert(!good.steps.some(x=>x.endsWith('-bad')||x.endsWith('-error')));
// Leave room for PNG load, animation completion, done and one favicon request.
assert(good.events.length+4<64);
for(const [fault,bad] of [
 ['copy-noop','canvas2d-copy'],['scale-noop','canvas2d-scaled'],
 ['scale-unscaled','canvas2d-scaled'],['upload-noop','webgl-canvas'],
 ['upload-stale','webgl-promoted'],['draw-noop','webgl-canvas'],['read-noop','webgl-canvas']]){
 const {steps}=run(fault);
 assert(steps.includes(bad+'-bad'),fault);
 assert(!steps.includes(bad+'-ok'),fault);
}
console.log('Canvas JS: positive path and 7 injected failures passed');
'''
        subprocess.run(["node", "-e", harness.replace("SCRIPT", json.dumps(script)).replace(
            "ALLOWED", json.dumps(allowed))], check=True)


if __name__ == "__main__":
    unittest.main()
