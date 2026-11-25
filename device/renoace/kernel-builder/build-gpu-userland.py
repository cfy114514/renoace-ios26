#!/usr/bin/env python3
"""Build the pinned Metal2/Turnip stack for iOS16; never installs it on a phone."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "out/community-pclm10"
SDK_PIN = "0222fd5413cf4b9af096f37b4621afa2688572f7"
PINS = ("720ef1ce9ae2a2068999a8675717418b9416283e", "85fda3b36405bcaea8bffc64aa4f2651dc90770d")
SIGNER_SHA256 = "dab9a7465f96aba3c81e793775510f745b91a46b6418e89f7317b5d8fc7bcea2"
WRITER_SYNC_SOURCE = "src/freedreno/vulkan/tu_knl_darwin.cc"
WRITER_SYNC_BEFORE = "4c115ed20843fa553a6d0ced0b0db525ded2351b128ea40c047f5ecab875662a"
WRITER_SYNC_BASELINES = (WRITER_SYNC_BEFORE,
                         "6ad9536910d2771a7f2eab46e1edf2feb9e3391a5d4b32ae048851a861e696cf")
WRITER_SYNC_AFTER = "f06425fa69822437bbda37c7dff81b9ba6a2870ad18bb45d767e16b963bb0cde"


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def check_macho(path, kind, resources=None):
    data = path.read_bytes()
    if len(data) < 32 or struct.unpack_from("<4I", data) != (0xfeedfacf, 0x100000c, 0, kind):
        raise ValueError(f"wrong arm64 Mach-O type: {path}")
    commands, size = struct.unpack_from("<2I", data, 16)
    end, pos, ios16, signed = 32 + size, 32, False, False
    if end > len(data):
        raise ValueError("truncated Mach-O commands")
    for _ in range(commands):
        if pos + 8 > end:
            raise ValueError("truncated Mach-O command")
        cmd, length = struct.unpack_from("<2I", data, pos)
        if length < 8 or length % 8 or pos + length > end:
            raise ValueError("invalid Mach-O command")
        if cmd == 0x32 and length >= 24:
            ios16 = struct.unpack_from("<2I", data, pos + 8) == (2, 0x100000)
        if cmd == 0x1d and length == 16:
            offset, count = struct.unpack_from("<2I", data, pos + 8)
            if offset < end or count < 12 or offset + count > len(data):
                raise ValueError("invalid code signature bounds")
            magic, total, entries = struct.unpack_from(">3I", data, offset)
            if magic != 0xfade0cc0 or total > count or total < 12 + entries * 8:
                raise ValueError("invalid code signature index")
            for index in range(entries):
                slot, relative = struct.unpack_from(">2I", data, offset + 12 + index * 8)
                if relative < 12 + entries * 8 or relative + 8 > total:
                    raise ValueError("invalid code signature blob offset")
                blob_magic, blob_size = struct.unpack_from(">2I", data, offset + relative)
                if blob_size < 8 or relative + blob_size > total:
                    raise ValueError("truncated code signature blob")
                if slot == 0 and blob_magic == 0xfade0c02 and blob_size >= 44:
                    directory = data[offset + relative:offset + relative + blob_size]
                    _, _, version, flags, hashes, _, special, pages, limit = struct.unpack_from(
                        ">9I", directory)
                    width, algorithm, _, shift = struct.unpack_from("4B", directory, 36)
                    if (not flags & 2 or version < 0x20000 or shift > 20 or
                            algorithm != 2 or width != 32 or not limit or limit > offset or
                            hashes < 44 + special * width or hashes + pages * width > blob_size or
                            pages != (limit + (1 << shift) - 1) >> shift):
                        raise ValueError("unsupported or invalid ad-hoc code directory")
                    for page in range(pages):
                        start = page << shift
                        digest = hashlib.sha256(data[start:min(start + (1 << shift), limit)]).digest()
                        if directory[hashes + page * width:hashes + (page + 1) * width] != digest:
                            raise ValueError("code page hash mismatch")
                    for index, content in (resources or {}).items():
                        if index > special or directory[hashes - index * width:hashes - (index - 1) * width] != hashlib.sha256(content).digest():
                            raise ValueError("signed bundle resource hash mismatch")
                    signed = True
        pos += length
    if pos != end or not ios16 or not signed:
        raise ValueError(f"missing iOS16 target or ad-hoc signature: {path}")
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def seal(output):
    signer = ROOT / "out/tools/rcodesign/rcodesign"
    if hashlib.sha256(signer.read_bytes()).hexdigest() != SIGNER_SHA256:
        raise ValueError("unexpected bundle signing tool")
    bundle = output / "SweetMetal2.bundle"
    for name in ("SweetMetal2.bundle/SweetMetal2", "SweetMetal2.bundle/libvulkan_freedreno.dylib", "m2vtest"):
        run("llvm-strip-18", "-S", "-x", output / name)
    for target in (bundle, output / "m2vtest"):
        run(signer, "sign", "--config-file", "/dev/null", "--timestamp-url", "none", target)
    resources = {1: (bundle / "Info.plist").read_bytes(),
                 3: (bundle / "_CodeSignature/CodeResources").read_bytes()}
    artifacts = {"SweetMetal2.bundle/SweetMetal2": check_macho(bundle / "SweetMetal2", 8, resources),
                 "SweetMetal2.bundle/libvulkan_freedreno.dylib": check_macho(bundle / "libvulkan_freedreno.dylib", 6),
                 "m2vtest": check_macho(output / "m2vtest", 2)}
    for name in ("SweetMetal2.bundle/Info.plist", "SweetMetal2.bundle/_CodeSignature/CodeResources"):
        data = (output / name).read_bytes()
        artifacts[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return artifacts


def prepare_bridge(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "NativeMetalBridge.rs", destination / "NativeMetalBridge.rs")
    text = (source / "NativeMetalObjects.rs").read_text()
    before = 'pub extern "C" fn nmb_render_encoder_new(command_buffer: *mut NmbCommandBuffer, descriptor: *const NmbRenderPassDescriptor)'
    after = 'pub extern "C" fn nmb_render_encoder_new_with_resolves(command_buffer: *mut NmbCommandBuffer, descriptor: *const NmbRenderPassDescriptor, resolves: *const NmbRenderPassResolves)'
    if text.count(before) != 1:
        raise ValueError("unexpected render encoder entry point")
    text = text.replace(before, after, 1)
    before = 'let encoder = get(command_buffer)?.0.render_command_encoder(&pass).map_err(e("render encoder"))?;'
    if text.count(before) != 1:
        raise ValueError("unexpected render encoder validation")
    text = text.replace(before, 'if !resolves.is_null() { pclm10_apply_resolves(&mut pass, get(resolves)?)?; }\n        ' + before, 1)
    text += "\n" + Path(__file__).with_name("pclm10_metal_resolve.rs").read_text()
    (destination / "NativeMetalObjects.rs").write_text(text)
    return destination / "NativeMetalBridge.rs"


def prepare_native_frontend(source, destination):
    headers = destination.parent / "bridge"
    headers.mkdir(exist_ok=True)
    (headers / "NativeMetalObjects.h").write_text(
        (source.parent / "bridge/NativeMetalObjects.h").read_text() + "\n" +
        Path(__file__).with_name("pclm10_metal_resolve.h").read_text())
    text = source.read_text()
    for before, after in (
        ('@property(nonatomic) NSUInteger offset,rowBytes;',
         '@property(nonatomic) NSUInteger offset,rowBytes,surfacePlane;'),
        ('- (NSUInteger)iosurfacePlane {return 0;}',
         '- (NSUInteger)iosurfacePlane {return _surfacePlane;}'),
        ('view.parent=(id<MTLTexture>)self;view.buffer=_buffer;view.offset=_offset;view.rowBytes=_rowBytes;',
         'view.parent=(id<MTLTexture>)self;view.buffer=_buffer;view.offset=_offset;view.rowBytes=_rowBytes;view.surfacePlane=_surfacePlane;'),
        ('static bool textureDescriptor(MTLTextureDescriptor *d,NmbTextureDescriptor *out) {',
         'static void pclm10_trace_canvas(NBTexture *,const char *,const void *,bool);\n'
          'static bool pclm10_surface_planes(IOSurfaceRef,NSUInteger,NSUInteger,NSUInteger,NmbIOSurfacePlane *);\n'
          'static void pclm10_trace_surface_import(IOSurfaceRef,NSUInteger,MTLTextureDescriptor *,const NmbIOSurfacePlane &,const char *);\n'
         'static bool textureDescriptor(MTLTextureDescriptor *d,NmbTextureDescriptor *out) {'),
        ('NSUInteger offset,NSUInteger row,bool surface) {',
          'NSUInteger offset,NSUInteger row,bool surface,const NmbIOSurfacePlane *planar=nullptr) {'),
        ('NmbTexture *handle=nmb_texture_new_on_buffer(buffer.handle,&descriptor,offset,row,surface);',
         'NmbTexture *handle=surface && planar?\n'
          '  nmb_texture_new_on_iosurface_plane(buffer.handle,&descriptor,planar):\n'
         '  nmb_texture_new_on_buffer(buffer.handle,&descriptor,offset,row,surface);'),
        (' if(!surface || !d || plane || IOSurfaceGetPlaneCount(surface))return nil;',
         ' if(!surface || !d)return nil;\n'
          ' NmbIOSurfacePlane layout={};\n'
          ' if(!pclm10_surface_planes(surface,plane,d.width,d.height,&layout)) {\n'
          '  pclm10_trace_surface_import(surface,plane,d,layout,"layout-refused");return nil;\n'
         ' }'),
        (' NBTexture *texture=textureOnBuffer(buffer,d,0,IOSurfaceGetBytesPerRow(surface),true);if(!texture)return nil;\n'
         ' texture.surface=(IOSurfaceRef)CFRetain(surface);return (id<MTLTexture>)texture;',
          ' NBTexture *texture=textureOnBuffer(buffer,d,layout.offset,layout.bytes_per_row,true,\n'
          '  IOSurfaceGetPlaneCount(surface)?&layout:nullptr);\n'
          ' pclm10_trace_surface_import(surface,plane,d,layout,texture?"ok":"texture-refused");\n'
         ' if(!texture)return nil;\n'
         ' texture.surface=(IOSurfaceRef)CFRetain(surface);texture.surfacePlane=plane;return (id<MTLTexture>)texture;'),
        ('static void flushSurfaces(NSMutableSet *surfaces) {',
         'static void flushSurfaces(NSMutableSet *surfaces,const char *phase,const void *command) {'),
        ('  gSurfaceFlushBytes+=it->second;gTimeSurfaceFlush.add(began);\n }\n}',
         '  gSurfaceFlushBytes+=it->second;gTimeSurfaceFlush.add(began);\n }\n'
         ' for(NBTexture *texture in surfaces)pclm10_trace_canvas(texture,phase,command,true);\n}'),
        ('\n flushSurfaces(_surfaces);',
         '\n flushSurfaces(_surfaces,self.status==MTLCommandBufferStatusCompleted?"completed":"failed",_handle);'),
        ('\n  flushSurfaces(_surfaces);',
         '\n  flushSurfaces(_surfaces,"before",_handle);'),
        (' if(texture && [(NBTexture *)texture surface])[_commandBuffer.surfaces addObject:texture];',
         ' if(texture && [(NBTexture *)texture surface])[_commandBuffer.surfaces addObject:texture];\n'
         ' if(texture)pclm10_trace_canvas((NBTexture *)texture,stage==2?"fragment":stage==1?"vertex":"compute",_commandBuffer.handle,false);'),
        ('  NBTexture *texture=(NBTexture *)a.texture;if(texture.surface)[_surfaces addObject:texture];',
         '  NBTexture *texture=(NBTexture *)a.texture;if(texture.surface)[_surfaces addObject:texture];\n'
         '  pclm10_trace_canvas(texture,"attachment",_handle,false);'),
        ('  if([(NBTexture *)o surface])[self.commandBuffer.surfaces addObject:o];',
         '  if([(NBTexture *)o surface])[self.commandBuffer.surfaces addObject:o];\n'
         '  pclm10_trace_canvas((NBTexture *)o,"blit",self.commandBuffer.handle,false);'),
        ('NmbRenderPassDescriptor pass={};', 'NmbRenderPassDescriptor pass={};NmbRenderPassResolves resolves={};'),
        ('auto attachment=[&](MTLRenderPassAttachmentDescriptor *a,NmbPassAttachment &out)->bool {',
         'auto attachment=[&](MTLRenderPassAttachmentDescriptor *a,NmbPassAttachment &out,NmbPassResolve &resolve)->bool {\n'
         '  if(a.resolveTexture) {\n'
         '   if(![(id)a.resolveTexture isKindOfClass:[NBTexture class]])return false;\n'
         '   NBTexture *target=(NBTexture *)a.resolveTexture;\n'
         '   if(target.surface)[_surfaces addObject:target];\n'
         '   [_resourceOwners addObject:target];\n'
         '   resolve.texture=target.handle;resolve.level=a.resolveLevel;resolve.slice=a.resolveSlice;resolve.depth_plane=a.resolveDepthPlane;\n'
         '  }'),
        ('attachment(c,pass.colors[i])', 'attachment(c,pass.colors[i],resolves.colors[i])'),
        ('attachment(d.depthAttachment,pass.depth)', 'attachment(d.depthAttachment,pass.depth,resolves.depth)'),
        ('attachment(d.stencilAttachment,pass.stencil)', 'attachment(d.stencilAttachment,pass.stencil,resolves.stencil)'),
        ('pass.depth.clear[0]=d.depthAttachment.clearDepth;pass.stencil.clear[0]=d.stencilAttachment.clearStencil;',
         'pass.depth.clear[0]=d.depthAttachment.clearDepth;pass.stencil.clear[0]=d.stencilAttachment.clearStencil;\n'
         ' resolves.depth.filter=d.depthAttachment.depthResolveFilter;resolves.stencil.filter=d.stencilAttachment.stencilResolveFilter;'),
        ('nmb_render_encoder_new(_handle,&pass)', 'nmb_render_encoder_new_with_resolves(_handle,&pass,&resolves)'),
        ('@interface NBSampler : NBObject\n@property(nonatomic) NmbSampler *handle;\n@end',
         '@interface NBSampler : NBObject\n@property(nonatomic) NmbSampler *handle;\n'
         '@property(nonatomic) NmbSamplerDescriptor descriptor;\n'
         '@property(nonatomic,strong) NBSampler *lodVariant;\n'
         '- (NBSampler *)withMinLOD:(float)minimum max:(float)maximum;\n@end'),
        ('@implementation NBSampler\n',
         '@implementation NBSampler\n'
         '- (NBSampler *)withMinLOD:(float)minimum max:(float)maximum {\n'
         ' if(_descriptor.lod_min==minimum && _descriptor.lod_max==maximum)return self;\n'
         ' @synchronized(self) {\n'
         '  if(_lodVariant && _lodVariant.descriptor.lod_min==minimum &&\n'
         '     _lodVariant.descriptor.lod_max==maximum)return _lodVariant;\n'
         '  NmbSamplerDescriptor descriptor=_descriptor;\n'
         '  descriptor.lod_min=minimum;descriptor.lod_max=maximum;\n'
         '  NmbSampler *handle=nmb_sampler_new(gDevice,&descriptor);\n'
         '  if(!handle)return nil;\n'
         '  NBSampler *variant=[NBSampler new];variant.handle=handle;variant.descriptor=descriptor;\n'
         '  // shortcut: cache the last clamp pair; expand only if profiling shows repeated alternating ranges.\n'
         '  _lodVariant=variant;return variant;\n'
         ' }\n}\n'),
        ('NBSampler *sampler=[NBSampler new];sampler.handle=handle;return (id<MTLSamplerState>)sampler;',
         'NBSampler *sampler=[NBSampler new];sampler.handle=handle;sampler.descriptor=s;return (id<MTLSamplerState>)sampler;'),
        ('- (void)bytes:(const void *)bytes length:(NSUInteger)length index:(NSUInteger)index stage:(uint32_t)stage {',
         '- (void)sampler:(id<MTLSamplerState>)sampler minLOD:(float)minimum maxLOD:(float)maximum\n'
         '          index:(NSUInteger)index stage:(uint32_t)stage {\n'
         ' if(!sampler){[self sampler:nil index:index stage:stage];return;}\n'
         ' if(![(id)sampler isKindOfClass:[NBSampler class]]){[_commandBuffer refuse:@"foreign sampler"];return;}\n'
         ' NBSampler *variant=[(NBSampler *)sampler withMinLOD:minimum max:maximum];\n'
         ' if(!variant){[_commandBuffer refuse:lastError()];return;}\n'
         ' [_commandBuffer.resourceOwners addObject:variant];\n'
         ' [self sampler:(id<MTLSamplerState>)variant index:index stage:stage];\n}\n'
         '- (void)bytes:(const void *)bytes length:(NSUInteger)length index:(NSUInteger)index stage:(uint32_t)stage {'),
        ('- (void)setSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:0];}',
         '- (void)setSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:0];}\n'
         '- (void)setSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)minimum lodMaxClamp:(float)maximum atIndex:(NSUInteger)i\n'
         ' {[self sampler:s minLOD:minimum maxLOD:maximum index:i stage:0];}'),
        ('- (void)setVertexSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:1];}',
         '- (void)setVertexSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:1];}\n'
         '- (void)setVertexSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)minimum lodMaxClamp:(float)maximum atIndex:(NSUInteger)i\n'
         ' {[self sampler:s minLOD:minimum maxLOD:maximum index:i stage:1];}'),
        ('- (void)setFragmentSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:2];}',
         '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:2];}\n'
         '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)minimum lodMaxClamp:(float)maximum atIndex:(NSUInteger)i\n'
         ' {[self sampler:s minLOD:minimum maxLOD:maximum index:i stage:2];}'),
        ('// hardware\'s families (the bridge\'s TARGET_FAMILIES, journaled with their waived rows as F lines). No legacy feature set is claimed: the\n'
         '// base implementation reads Apple tables this device does not have.',
         '// hardware\'s families (the bridge\'s TARGET_FAMILIES, with waived rows journaled as F lines).\n'
         '// The one legacy ANGLE gate follows the existing Apple3 answer and retains those waivers.'),
        ('- (BOOL)supportsFeatureSet:(MTLFeatureSet)set {(void)set;return NO;}',
         '/* ANGLE on 20H392 gates Metal on the legacy equivalent of its Apple3 query. */\n'
         '- (BOOL)supportsFeatureSet:(MTLFeatureSet)set {\n'
         ' return set==MTLFeatureSet_iOS_GPUFamily3_v1 &&\n'
         '  [(id<MTLDevice>)self supportsFamily:MTLGPUFamilyApple3];\n'
         '}'),
        ('extern "C" void sys_dcache_flush(void *start, size_t length);',
         '#include <unistd.h>\n#include <string.h>\nextern "C" void sm2_logs(const char *);\n'
         'extern "C" void sys_dcache_flush(void *start, size_t length);'),
        (' std::lock_guard<std::mutex> lock(gJournalLock);\n',
         ' std::lock_guard<std::mutex> lock(gJournalLock);\n'
         ' if(!strcmp(getprogname(),"com.apple.WebKit.GPU"))\n'
         '  for(size_t at=0;at<line.size();at+=500)\n'
         '   sm2_logs(("journal "+std::to_string(at)+" "+line.substr(at,500)).c_str());\n'),
        ('@interface NBLibrary : NBObject\n@property(nonatomic) NmbLibrary *handle;\n@end',
         '@interface NBLibrary : NBObject\n@property(nonatomic) NmbLibrary *handle;\n'
         '@property(nonatomic,strong) id<MTLLibrary> sourceLibrary;\n@end\n'
         'static NmbLibrary *pclm10_source_function_library(id<MTLLibrary>,NSString *,NSError **);'),
        ('- (NSArray<NSString *> *)functionNames {\n',
         '- (NSArray<NSString *> *)functionNames {\n'
         ' if(_sourceLibrary)return _sourceLibrary.functionNames;\n'),
        (' NmbFunction *handle=nmb_function_new_specialized(_handle,name.UTF8String,constants.data(),(uint32_t)constants.size());gTimeFunction.add(functionBegan);',
         ' NmbLibrary *sourceHandle=_sourceLibrary?pclm10_source_function_library(_sourceLibrary,name,error):nullptr;\n'
         ' if(_sourceLibrary && !sourceHandle){gTimeFunction.add(functionBegan);return nil;}\n'
         ' NmbFunction *handle=nmb_function_new_specialized(sourceHandle?:_handle,name.UTF8String,constants.data(),(uint32_t)constants.size());\n'
         ' nmb_library_release(sourceHandle);gTimeFunction.add(functionBegan);'),
        (' NmbFunction *handle=name?nmb_function_new(_handle,name.UTF8String):nullptr;gTimeFunction.add(functionBegan);',
         ' NmbLibrary *sourceHandle=name && _sourceLibrary?pclm10_source_function_library(_sourceLibrary,name,nil):nullptr;\n'
         ' if(_sourceLibrary && !sourceHandle){gTimeFunction.add(functionBegan);return nil;}\n'
         ' NmbFunction *handle=name?nmb_function_new(sourceHandle?:_handle,name.UTF8String):nullptr;\n'
         ' nmb_library_release(sourceHandle);gTimeFunction.add(functionBegan);'),
    ):
        if text.count(before) != 1:
            raise ValueError("unexpected native Metal frontend block")
        text = text.replace(before, after)
    text += "\n" + (Path(__file__).with_name("pclm10_metal_source.inc")).read_text()
    destination.write_text(text)
    return destination


def prepare_frontend(source, destination):
    text = source.read_text()
    start = "\t\tchar cache[256];\n"
    end = "\t\t/* plain rows everywhere:"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError("unexpected Metal frontend cache block")
    first, last = text.index(start), text.index(end)
    if first >= last:
        raise ValueError("invalid Metal frontend cache block")
    cache = '''\t\tchar cache[1024];
\t\tNSString *cacheRoot = [NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES) firstObject];
\t\tNSString *cachePath = [[cacheRoot stringByAppendingPathComponent:@"metal2vulkan"]
\t\t    stringByAppendingPathComponent:[NSString stringWithUTF8String:getprogname()]];
\t\tNSError *cacheError = nil;
\t\tif (!cachePath || ![[NSFileManager defaultManager] createDirectoryAtPath:cachePath
\t\t    withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions: @0700} error:&cacheError] ||
\t\t    ![cachePath getFileSystemRepresentation:cache maxLength:sizeof(cache)]) {
\t\t\tsm2_log("cache unavailable: %s", cacheError ? [[cacheError localizedDescription] UTF8String] : "invalid cache path");
\t\t\treturn;
\t\t}
'''
    text = text[:first] + cache + text[last:]
    for before, after in (
        ('@implementation NBDeviceMethods (SweetMetal2)\n',
         '@implementation NBDeviceMethods (SweetMetal2)\n'
         '/* CoreImage queries unified RAM separately from threadgroup storage. */\n'
         '- (uint64_t)sharedMemorySize { return [[NSProcessInfo processInfo] physicalMemory]; }\n'
         '- (uint64_t)dedicatedMemorySize { return 0; }\n'
         '/* shortcut: refuse Apple library stitching until the bridge implements its descriptors. */\n'
         '- (id<MTLLibrary>)newLibraryWithStitchedDescriptor:(MTLStitchedLibraryDescriptor *)descriptor error:(NSError **)error\n'
         '{\n'
         '\tif (error) *error = [NSError errorWithDomain:MTLLibraryErrorDomain code:MTLLibraryErrorUnsupported\n'
         '\t    userInfo:@{NSLocalizedDescriptionKey: @"SweetMetal2 does not implement function stitching"}];\n'
         '\tsm2_log("function stitching unsupported");\n'
         '\treturn nil;\n'
         '}\n'
         '- (id<MTLLibrary>)newLibraryWithStitchedDescriptor:(MTLStitchedLibraryDescriptor *)descriptor\n'
         '    destinationBinaryArchive:(id)archive error:(NSError **)error\n'
         '{ return [self newLibraryWithStitchedDescriptor:descriptor error:error]; }\n'
         '- (void)newLibraryWithStitchedDescriptor:(MTLStitchedLibraryDescriptor *)descriptor\n'
         '    completionHandler:(void (^)(id<MTLLibrary>, NSError *))completion\n'
         '{\n'
         '\tNSError *error = nil;\n'
         '\tid<MTLLibrary> library = [self newLibraryWithStitchedDescriptor:descriptor error:&error];\n'
         '\tcompletion(library, error);\n'
         '}\n'),
        ('\tstatic int console = -2, file = -2;\n'
         '\tif (console == -2)\n\t\tconsole = open("/dev/console", O_WRONLY | O_NOCTTY);\n'
         '\tif (file == -2)\n\t\tfile = open("/var/local/mtl2.log", O_WRONLY | O_APPEND);\n'
         '\tif (console >= 0)\n\t\twrite(console, buf, (size_t)n);\n'
         '\tif (file >= 0)\n\t\twrite(file, buf, (size_t)n);',
         '\t/* Daemons may close startup descriptors; do not retain their numbers. */\n'
         '\tint console = open("/dev/console", O_WRONLY | O_NOCTTY);\n'
         '\tif (console >= 0) { write(console, buf, (size_t)n); close(console); }\n'
         '\tint file = open("/var/local/mtl2.log", O_WRONLY | O_APPEND);\n'
         '\tif (file >= 0) { write(file, buf, (size_t)n); close(file); }'),
        ('#include <sys/stat.h>',
         '#include <sys/stat.h>\n#include <sys/sysctl.h>\n#include <errno.h>\n#include <time.h>\n'
         'extern "C" int memorystatus_control(uint32_t, int32_t, uint32_t, void *, size_t);'),
        ('double t0 = CFAbsoluteTimeGetCurrent();',
         'uint64_t t0 = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);'),
        ('(CFAbsoluteTimeGetCurrent() - t0) * 1000',
         '(clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - t0) / 1000000.0'),
        ('\t\t\tdevice = native_bridge_metal_open(turnip.UTF8String, cache, registryID, missing);',
         '\t\t\tdevice = native_bridge_metal_open(turnip.UTF8String, cache, registryID, missing);\n'
         '\t\t\tif (device) {\n'
         '\t\t\t\t/* iOS16 validates functions before assigning a pipeline descriptor. */\n'
         '\t\t\t\tClass function = objc_getClass("NBFunction");\n'
         '\t\t\t\tProtocol *protocol = @protocol(MTLFunction);\n'
         '\t\t\t\tif (!function || (!class_addProtocol(function, protocol) &&\n'
         '\t\t\t\t    !class_conformsToProtocol(function, protocol))) {\n'
         '\t\t\t\t\tsm2_log("MTLFunction protocol unavailable");\n'
         '\t\t\t\t\tdevice = nil;\n'
         '\t\t\t\t} else {\n'
         '\t\t\t\t\tsm2_log("MTLFunction adopted");\n'
         '\t\t\t\t}\n'
         '\t\t\t\tuint64_t ram = 0; size_t size = sizeof(ram);\n'
         '\t\t\t\tint ramStatus = sysctlbyname("hw.memsize", &ram, &size, NULL, 0);\n'
         '\t\t\t\tstruct { int32_t active; uint32_t activeAttr; int32_t inactive; uint32_t inactiveAttr; } limits = {};\n'
         '\t\t\t\tint status = memorystatus_control(8, getpid(), 0, &limits, sizeof(limits));\n'
         '\t\t\t\tint limitError = status < 0 ? errno : 0;\n'
         '\t\t\t\tsm2_log("resources RAM=%llu MiB sysctl=%d active=%d inactive=%d status=%d errno=%d",\n'
         '\t\t\t\t    (unsigned long long)(ram >> 20), ramStatus, limits.active, limits.inactive, status, limitError);\n'
         '\t\t\t\tsm2_log("memory shared=%llu dedicated=%llu",\n'
         '\t\t\t\t    (unsigned long long)[device sharedMemorySize], (unsigned long long)[device dedicatedMemorySize]);\n'
         '\t\t\t}'),
        ('if (!strcmp(getprogname(), "backboardd"))',
         'if (!strcmp(getprogname(), "backboardd") || !strcmp(getprogname(), "SpringBoard"))'),
        ('\tFILE *f = fopen("/var/local/mtl2-clients", "r");\n\tif (!f)\n\t\treturn false;',
         '\tbool browser = !strcmp(getprogname(), "MobileSafari") || !strcmp(getprogname(), "com.apple.WebKit.GPU") ||\n'
         '\t    !strcmp(getprogname(), "com.apple.WebKit.WebContent");\n'
         '\tFILE *f = fopen("/var/local/mtl2-clients", "r");\n\tif (!f)\n\t\treturn browser;'),
        ('\tbool yes = false;', '\tbool yes = browser;'),
        ('if (device && strcmp(getprogname(), "backboardd") != 0)',
         'if (device && strcmp(getprogname(), "backboardd") != 0 &&\n'
         '\t\t    strcmp(getprogname(), "SpringBoard") != 0 && strcmp(getprogname(), "MobileSafari") != 0 &&\n'
         '\t\t    strcmp(getprogname(), "com.apple.WebKit.GPU") != 0 &&\n'
         '\t\t    strcmp(getprogname(), "com.apple.WebKit.WebContent") != 0)'),
        ('if (device && !strcmp(getprogname(), "backboardd"))',
         'if (device) {\n'
         '\t\t\tSEL xr = sel_registerName("supportsExtendedXR10Formats");\n'
         '\t\t\tMethod method = class_getInstanceMethod(object_getClass(device), xr);\n'
         '\t\t\tsm2_log("formats extendedXR10=%d", method ?\n'
         '\t\t\t    (int)((BOOL (*)(id, SEL))method_getImplementation(method))(device, xr) : -1);\n'
         '\t\t}\n'
         '\t\tif (device && (!strcmp(getprogname(), "backboardd") || !strcmp(getprogname(), "SpringBoard") ||\n'
         '\t\t\t    !strcmp(getprogname(), "MobileSafari") || !strcmp(getprogname(), "com.apple.WebKit.GPU") ||\n'
         '\t\t\t    !strcmp(getprogname(), "com.apple.WebKit.WebContent")))'),
        ('\t\t\t\t\tsleep(10);',
         '\t\t\t\t\tsleep(10);\n'
         '\t\t\t\t\t/* shortcut: log compositor work during bring-up; gate after hardware presentation is verified. */\n'
         '\t\t\t\t\tchar status[500];\n'
         '\t\t\t\t\tnative_bridge_metal_status(status, sizeof(status));\n'
          '\t\t\t\t\tsm2_log("compositor %s", status);\n'
          '\t\t\t\t\tchar telemetry[8192], *save = NULL;\n'
          '\t\t\t\t\tnative_bridge_metal_telemetry(telemetry, sizeof(telemetry));\n'
          '\t\t\t\t\tfor (char *row = strtok_r(telemetry, "\\n", &save); row; row = strtok_r(NULL, "\\n", &save))\n'
          '\t\t\t\t\t\tif (row[0] == \'T\' || row[0] == \'G\' || row[0] == \'J\' || row[0] == \'V\' ||\n'
          '\t\t\t\t\t\t    (!strcmp(getprogname(), "backboardd") && (row[0] == \'K\' || row[0] == \'E\' || row[0] == \'A\')))\n'
          '\t\t\t\t\t\t\tsm2_log("profile %s", row);'),
    ):
        if text.count(before) != 1:
            raise ValueError("unexpected Metal compositor policy or telemetry block")
        text = text.replace(before, after, 1)
    destination.write_text(text)
    return destination


def prepare_probe(source, destination):
    text = source.read_text()
    entry = "int main(int argc, char **argv)\n{\n"
    if text.count(entry) != 1:
        raise ValueError("unexpected render probe entry point")
    text = text.replace("#include <sys/stat.h>",
                        "#include <sys/stat.h>\n#include <sys/sysctl.h>\n#include <stdint.h>\n#include <errno.h>\n"
                        "extern int memorystatus_control(uint32_t, int32_t, uint32_t, void *, size_t);")
    # sweetnull routes the launchd job's /dev/null stream to the kernel console.
    console = '''\tif (!freopen("/dev/null", "w", stdout) || !freopen("/dev/null", "w", stderr)) return 1;
\tsetvbuf(stdout, NULL, _IONBF, 0);
\tprintf("m2vtest: console tee active\\n");
\tuint64_t ram = 0;
\tsize_t ram_size = sizeof(ram);
\tint ram_status = sysctlbyname("hw.memsize", &ram, &ram_size, NULL, 0);
\tstruct { int32_t active; uint32_t active_attr; int32_t inactive; uint32_t inactive_attr; } limits = {0};
\tint limits_status = memorystatus_control(8, getpid(), 0, &limits, sizeof(limits));
\tint limits_errno = limits_status < 0 ? errno : 0;
\tprintf("m2vtest: RAM=%llu MiB sysctl=%d limit-active=%d MiB limit-inactive=%d MiB status=%d errno=%d\\n",
\t    (unsigned long long)(ram >> 20), ram_status, limits.active, limits.inactive, limits_status, limits_errno);
\tif (limits_status < 0) return 1;
\t/* shortcut: raise this root probe's limits directly until launchd policy is repaired. */
\tif ((limits.active > 0 && limits.active < 2048) || (limits.inactive > 0 && limits.inactive < 2048)) {
\t    if (limits.active > 0 && limits.active < 2048) limits.active = 2048;
\t    if (limits.inactive > 0 && limits.inactive < 2048) limits.inactive = 2048;
\t    int set_status = memorystatus_control(7, getpid(), 0, &limits, sizeof(limits));
\t    int set_errno = set_status < 0 ? errno : 0;
\t    limits_status = memorystatus_control(8, getpid(), 0, &limits, sizeof(limits));
\t    limits_errno = limits_status < 0 ? errno : 0;
\t    printf("m2vtest: limit-update uid=%u set=%d errno=%d active=%d MiB inactive=%d MiB read=%d errno=%d\\n",
\t        (unsigned)getuid(), set_status, set_errno, limits.active, limits.inactive, limits_status, limits_errno);
\t    if (set_status < 0 || limits_status < 0 || (limits.active > 0 && limits.active < 2048) ||
\t        (limits.inactive > 0 && limits.inactive < 2048)) return 1;
\t}
'''
    destination.write_text(text.replace(entry, entry + console, 1))
    return destination


def prepare_turnip_writer_sync(mesa, source):
    path = mesa / WRITER_SYNC_SOURCE
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if (source["head"] != PINS[1] or
            source["modified_and_added_files"][WRITER_SYNC_SOURCE] not in
            (*WRITER_SYNC_BASELINES, WRITER_SYNC_AFTER) or
            digest not in (*WRITER_SYNC_BASELINES, WRITER_SYNC_AFTER)):
        raise ValueError("unexpected Turnip writer sync baseline")
    patch = ROOT / "references/ios-flame/phone/metal2/bridge/patches/mesa/0104-iosurface-writer-sync.patch"
    patch_sha = hashlib.sha256(patch.read_bytes()).hexdigest()
    record = {"patch": patch.relative_to(ROOT).as_posix(),
              "source_sha256": patch_sha, "applied_sha256": patch_sha}
    matches = [item for item in source["patches"] if item["patch"] == record["patch"]]
    if matches and matches != [record]:
        raise ValueError("unexpected Turnip writer sync patch record")
    replay = runpy.run_path(str(ROOT / "tools/prepare_renoace_gpu.py"))
    replay["apply_surface_writer_sync"](mesa, "mesa")
    if hashlib.sha256(path.read_bytes()).hexdigest() != WRITER_SYNC_AFTER:
        raise ValueError("Turnip writer sync replay differs from the frozen candidate")
    source["modified_and_added_files"][WRITER_SYNC_SOURCE] = WRITER_SYNC_AFTER
    if not matches:
        source["patches"].append(record)


def build(sdk, output):
    pin = subprocess.check_output(["git", "-C", str(sdk.parent), "rev-parse", "HEAD"], text=True).strip()
    if pin != SDK_PIN or sdk.name != "iPhoneOS16.5.sdk":
        raise ValueError("SDK pin mismatch")
    manifest = json.loads((BASE / "metal2-prepared-sources.json").read_text())
    sources = manifest["sources"]
    if tuple(source["head"] for source in sources) != PINS:
        raise ValueError("GPU source pin mismatch")
    for source in sources:
        directory = ROOT / source["directory"]
        for name, expected in source["modified_and_added_files"].items():
            actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
            # A repeated build may already contain this one verified local overlay.
            replayed_writer = (source is sources[1] and name == WRITER_SYNC_SOURCE and
                               expected in WRITER_SYNC_BASELINES and actual == WRITER_SYNC_AFTER)
            if actual != expected and not replayed_writer:
                raise ValueError(f"prepared GPU source changed: {name}")
    metal, mesa = (ROOT / source["directory"] for source in sources)
    prepare_turnip_writer_sync(mesa, sources[1])
    runpy.run_path(str(Path(__file__).with_name("build.py")))["normalize_scripts"](mesa)
    phone = ROOT / "references/ios-flame/phone"
    output.mkdir(parents=True, exist_ok=True)
    bridge = output / "bridge"
    bridge.mkdir(exist_ok=True)
    prepared_bridge = prepare_bridge(phone / "metal2/bridge", bridge)
    fixtures = metal / "crates/metal2vulkan-validation/fixtures/public"
    for source, target in ((fixtures / "examples/runtime_examples.ll", bridge / "runtime_examples.air"),
                           (fixtures / "kernel_function_constant_gate_fold.ll", bridge / "function_constant.air")):
        run("llvm-as-20", source, "-o", target)
    cargo = (f'[package]\nname = "native-metal-bridge"\nversion = "0.1.0"\nedition = "2024"\n'
             f'rust-version = "1.98"\n[workspace]\n[lib]\ncrate-type = ["staticlib"]\n'
             f'path = "{prepared_bridge}"\n[dependencies]\n'
             f'metal2vulkan = {{ path = "{metal}/crates/metal2vulkan", features = ["ash"] }}\n'
             f'metal2vulkan-runtime = {{ path = "{metal}/crates/metal2vulkan-runtime" }}\n'
             'libc = "0.2"\nsha2 = { version = "0.10", features = ["asm"] }\n'
             '[profile.release]\npanic = "unwind"\ndebug = 1\n')
    (bridge / "Cargo.toml").write_text(cargo)
    env = dict(os.environ, NMB_FIXTURE_AIR=str(bridge / "runtime_examples.air"),
               NMB_FC_AIR=str(bridge / "function_constant.air"), IPHONEOS_DEPLOYMENT_TARGET="16.0",
               SDKROOT=str(sdk), CC_aarch64_apple_ios="clang-18", AR_aarch64_apple_ios="llvm-ar-18",
               CFLAGS_aarch64_apple_ios=f"-target arm64-apple-ios16.0 -isysroot {sdk} -mcpu=cortex-a55+crypto",
               RUSTFLAGS="-C target-cpu=cortex-a55", CARGO_BUILD_JOBS="4")
    run("cargo", "+1.98.0", "build", "--release", "--manifest-path", bridge / "Cargo.toml",
        "--target", "aarch64-apple-ios", "--target-dir", output / "cargo-target", env=env)
    archive = output / "cargo-target/aarch64-apple-ios/release/libnative_metal_bridge.a"
    if archive.read_bytes()[:8] != b"!<arch>\n":
        raise ValueError("bridge did not produce an archive")
    flags = ["-target", "arm64-apple-ios16.0", "-mcpu=cortex-a55+crypto", "-isysroot", str(sdk),
             "-fstack-protector-strong"]
    link = [*flags, "-fuse-ld=lld", "--ld-path=/usr/bin/ld64.lld-18", "-mlinker-version=609", "-Wl,-adhoc_codesign"]
    cross = output / "ios16.cross"
    cross.write_text("[binaries]\nc = 'clang-18'\ncpp = 'clang++-18'\nobjc = 'clang-18'\n"
                     "ar = 'llvm-ar-18'\nstrip = 'llvm-strip-18'\npkg-config = '/usr/bin/false'\n"
                     "[host_machine]\nsystem = 'darwin'\ncpu_family = 'aarch64'\ncpu = 'arm64'\nendian = 'little'\n"
                     "[properties]\nneeds_exe_wrapper = true\n[built-in options]\n" +
                     "".join(f"{language}{suffix} = {values!r}\n" for language in ("c", "cpp", "objc")
                             for suffix, values in (("_args", flags), ("_link_args", link))))
    turnip = output / "turnip"
    options = ["-Dgallium-drivers=", "-Dvulkan-drivers=freedreno", "-Dfreedreno-kmds=darwin",
               "-Dtu-darwin-abi-dir=" + str(Path(__file__).parent), "-Dplatforms=macos", "-Dglx=disabled",
               "-Degl=disabled", "-Dgbm=disabled", "-Dopengl=false", "-Dgles1=disabled", "-Dgles2=disabled",
               "-Dllvm=disabled", "-Dshared-glapi=disabled", "-Dxmlconfig=disabled", "-Dshader-cache=disabled",
               "-Dtools=", "-Dbuild-tests=false", "-Dvideo-codecs=", "-Dvulkan-layers=", "-Dlibunwind=disabled",
               "-Dlmsensors=disabled", "-Dvalgrind=disabled", "-Dexpat=disabled", "-Dzstd=disabled",
               "-Dbuildtype=release", "-Db_ndebug=true"]
    if (turnip / "build.ninja").exists():
        run("meson", "configure", turnip, *options)
    else:
        run("meson", "setup", turnip, mesa, "--wrap-mode=nodownload", "--cross-file", cross, *options)
    run("ninja", "-C", turnip, "-j4", "src/freedreno/vulkan/libvulkan_freedreno.dylib")
    dylib = turnip / "src/freedreno/vulkan/libvulkan_freedreno.dylib"
    bundle = output / "SweetMetal2.bundle"
    bundle.mkdir(exist_ok=True)
    common = ["clang-18", *link, "-O2", "-Wl,-dead_strip"]
    frontend = prepare_frontend(phone / "metal2/SweetMetal2.mm", bridge / "SweetMetal2.mm")
    native_frontend = prepare_native_frontend(
        phone / "metal2/NativeBridgeMetalFrontend.mm", bridge / "NativeBridgeMetalFrontend.mm")
    run(*common, "-I" + str(phone / "metal2"),
        "-x", "objective-c++", "-std=c++17", "-fobjc-arc", "-bundle",
        frontend, native_frontend,
        "-x", "none", archive, "-lc++", "-framework", "Foundation", "-framework", "Metal",
        "-framework", "IOSurface", "-framework", "IOKit", "-framework", "CoreFoundation",
        "-o", bundle / "SweetMetal2")
    shutil.copyfile(dylib, bundle / dylib.name)
    shutil.copyfile(phone / "metal2/Info.plist", bundle / "Info.plist")
    probe = prepare_probe(phone / "metal2/m2vtest.c", bridge / "m2vtest.c")
    run(*common, "-I" + str(phone / "metal2"), probe, archive, "-o", output / "m2vtest")
    artifacts = seal(output)
    abi = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in
           (Path(__file__).with_name("NativeAdrenoABI.h"), phone / "turnip/NativeAdrenoABI.h")}
    (output / "build.json").write_text(json.dumps({"sdk_pin": SDK_PIN, "sources": manifest, "abi": abi,
                                                   "frontend_cache_policy": "per-user caches directory, mode 0700",
                                                   "probe_minimum_positive_memlimit_mib": 2048,
                                                   "frontend_prepared_sha256": hashlib.sha256(frontend.read_bytes()).hexdigest(),
                                                   "native_frontend_prepared_sha256": hashlib.sha256(native_frontend.read_bytes()).hexdigest(),
                                                   "resolve_bridge_abi": "pclm10-resolve-v1",
                                                   "objects_prepared_sha256": hashlib.sha256((bridge / "NativeMetalObjects.rs").read_bytes()).hexdigest(),
                                                   "objects_header_prepared_sha256": hashlib.sha256((bridge / "bridge/NativeMetalObjects.h").read_bytes()).hexdigest(),
                                                   "probe_prepared_sha256": hashlib.sha256(probe.read_bytes()).hexdigest(),
                                                   "signer_sha256": SIGNER_SHA256,
                                                   "artifacts": artifacts, "installed": False,
                                                   "hardware_verified": False}, indent=2) + "\n")
    print("GPU_USERLAND_BUILT", json.dumps(artifacts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sdk", "out"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    build(args.sdk, args.out)
