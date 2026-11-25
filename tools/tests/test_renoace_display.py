"""Run the prepared presenter against bounded memory and GPU callbacks."""
from pathlib import Path
import importlib.util
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
FRAMEBUFFER = ROOT / "out/community-pclm10/xnu-gpu/iokit/Kernel/arm/SweetFramebuffer.cpp"


class DisplayTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("c++") and FRAMEBUFFER.is_file(),
                         "requires native C++ and prepared PCLM10 display")
    def test_refresh_period_and_deadlines_survive_slow_copies(self):
        spec = importlib.util.spec_from_file_location("gpu_preparer", ROOT / "tools/prepare_renoace_gpu.py")
        preparer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(preparer)
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            framebuffer = stage / FRAMEBUFFER.relative_to(ROOT / "out/community-pclm10/xnu-gpu")
            framebuffer.parent.mkdir(parents=True)
            shutil.copyfile(FRAMEBUFFER, framebuffer)
            if "fPresentRec[SWEET_FB_SWAP_REC_SIZE]" not in framebuffer.read_text():
                preparer.apply_present_snapshot(stage)
            text = framebuffer.read_text()
        self.assertIn("uint8_t       fPresentRec[SWEET_FB_SWAP_REC_SIZE];", text)
        start = text.index("static uint64_t sweet_fb_swap_count;\n\nvoid\nAppleCLCD::vsyncFired")
        callback = text[start:text.index("void\nAppleCLCD::addClient(", start)]
        start = text.index("void\nAppleCLCD::swap(")
        swap = text[start:text.index("static uint32_t sweet_fb_gpu_why_logged;", start)]
        source = r'''
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>
constexpr unsigned SWEET_FB_VSYNC_US=16667, SWEET_FB_NOTIFY_VSYNC=5, SWEET_FB_SWAP_REC_SIZE=0x46c;
static uint64_t clockNow=19200000, copyCost=192000;
static bool swapDuringPresent=false, locked=false;
static uint64_t mach_absolute_time() {return clockNow;}
static void nanoseconds_to_absolutetime(uint64_t n,uint64_t *a) {*a=n*192/10000;}
static void absolutetime_to_nanoseconds(uint64_t a,uint64_t *n) {*n=a*10000/192;}
struct OSObject {};
struct IOTimerEventSource {
    uint64_t deadline=0; unsigned arms=0;
    void wakeAtTime(uint64_t d) {deadline=d;arms++;}
} timer;
struct IOMobileFramebufferUserClient {
    uint64_t values[6]={}; unsigned calls=0;
    void notify(unsigned kind,uint64_t *v,unsigned n) {
        assert(kind==5 && n==6 && timer.deadline>clockNow);
        memcpy(values,v,sizeof(values));calls++;
    }
} client;
struct Clients {
    unsigned getCount() {return 1;}
    void *getObject(unsigned) {return &client;}
} clients;
static void IOLockLock(void *) {assert(!locked);locked=true;}
static void IOLockUnlock(void *) {assert(locked);locked=false;}
static void IOLog(const char *,...) {}
static void *IOMallocData(unsigned) {abort();}
static void IOFreeData(void *,unsigned) {abort();}
struct AppleCLCD : OSObject {
    uint64_t fVsyncCount=0,fNextVsync=0,fVsyncAbs=0;
    uint64_t fStatStart=0,fStatSwaps=0,fStatPresents=0,fStatPresentAbs=0;
    void *fLock=nullptr; Clients *fClients=&clients;
    bool fPowerOff=false,fDirty=true;
    uint32_t fFadeStep=7,fHeight=0,fWidth=0,fRowBytes=0,fFlushTicks=1;
    uintptr_t fPixels=0;
    uint8_t fPending[SWEET_FB_SWAP_REC_SIZE]={};
    uint8_t fPresentRec[SWEET_FB_SWAP_REC_SIZE]={};
    uint8_t lastRecord[SWEET_FB_SWAP_REC_SIZE]={};
    unsigned copies=0;
    void swap(const uint8_t *);
    void present(const uint8_t *rec) {
        assert(timer.deadline>clockNow && !locked);
        memcpy(lastRecord,rec,sizeof(lastRecord));
        if(swapDuringPresent) {
            uint8_t next[SWEET_FB_SWAP_REC_SIZE];memset(next,0x5a,sizeof(next));
            swap(next);
            assert(!memcmp(rec,lastRecord,sizeof(lastRecord)) && fDirty);
            swapDuringPresent=false;
        }
        copies++;clockNow+=copyCost;
    }
    static void vsyncFired(OSObject *,IOTimerEventSource *);
};
''' + callback + swap + r'''
int main() {
    (void)IOMallocData;(void)IOFreeData;
    AppleCLCD fb;
    uint64_t began=clockNow;
    fb.vsyncFired(&fb,&timer);
    assert(fb.fVsyncAbs==320006 && fb.copies==1 && !fb.fDirty);
    assert(client.values[2]==began && client.values[4]==fb.fVsyncAbs && client.values[5]==0);
    assert(timer.deadline==began+fb.fVsyncAbs && timer.arms==1);
    assert(fb.fStatPresentAbs==copyCost);
    clockNow=timer.deadline;fb.fDirty=true;
    fb.vsyncFired(&fb,&timer);
    assert(timer.deadline==began+2*fb.fVsyncAbs && fb.copies==2);
    clockNow=timer.deadline+5*fb.fVsyncAbs;uint64_t late=clockNow;
    fb.vsyncFired(&fb,&timer);
    assert(timer.deadline==late+fb.fVsyncAbs && fb.copies==2);
    fb.fPowerOff=true;fb.fDirty=true;clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==2 && fb.fDirty && timer.arms==4);
    fb.fPowerOff=false;clockNow=timer.deadline;
    uint8_t rec[SWEET_FB_SWAP_REC_SIZE];memset(rec,0xa5,sizeof(rec));fb.swap(rec);
    swapDuringPresent=true;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==3 && fb.fDirty);
    assert(!memcmp(fb.lastRecord,rec,sizeof(rec)));
    clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==4 && !fb.fDirty);
    memset(rec,0x5a,sizeof(rec));assert(!memcmp(fb.lastRecord,rec,sizeof(rec)));
    fb.fFlushTicks=2;fb.fVsyncCount=6;fb.swap(rec);clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==4 && fb.fDirty);
    memset(rec,0x3c,sizeof(rec));fb.swap(rec);clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==5 && !fb.fDirty);
    assert(!memcmp(fb.lastRecord,rec,sizeof(rec)));
    clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.copies==5 && !fb.fDirty);
    fb.fVsyncCount=299;clockNow=timer.deadline;
    fb.vsyncFired(&fb,&timer);assert(fb.fStatPresents==0 && fb.fStatPresentAbs==0 && !locked);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "pacing.cc").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "pacing.cc"),
                            "-o", str(path / "pacing")], check=True)
            subprocess.run([str(path / "pacing")], check=True)

    @unittest.skipUnless(shutil.which("c++") and FRAMEBUFFER.is_file(),
                         "requires native C++ and prepared PCLM10 display")
    def test_actual_presenter_pins_bounded_pages_and_releases_failed_imports(self):
        text = FRAMEBUFFER.read_text()
        start = text.index("bool\nAppleCLCD::presentGPU(")
        presenter = text[start:text.index("void\nAppleCLCD::present(const", start)]
        hid = (FRAMEBUFFER.parent / "hid/SweetHID.cpp").read_text()
        start = hid.index("\tif (sweet_display_fit_w > 0")
        touch = hid[start:hid.index("\tbool moved = down &&", start)]
        source = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
constexpr unsigned PAGE_SIZE=16384, PAGE_MASK=PAGE_SIZE-1;
constexpr unsigned SWEET_FB_LAYERS=4, SWEET_FB_GPU_ROWBYTES=4352;
constexpr unsigned SWEET_FB_FORMAT_BGRA=0x42475241;
constexpr int kIOReturnSuccess=0, kIOMemoryMapperNone=0;
using IOByteCount=uint64_t;
using addr64_t=uint64_t;
struct Memory {
    uint64_t length=PAGE_SIZE, physical=0x100000;
    unsigned preparations=0, completions=0;
    int result=0;
    uint64_t getLength() {return length;}
    int prepare() {preparations++;return result;}
    void complete() {completions++;}
    uint64_t getPhysicalSegment(uint64_t offset, IOByteCount *segment, int) {
        *segment=PAGE_SIZE; return physical+offset;
    }
} memory;
struct SweetSurface {
    uint32_t pixelFormat=SWEET_FB_FORMAT_BGRA, elementWidth=1, elementHeight=1;
    uint32_t bytesPerElement=4, planeCount=0, bytesPerRow=64, width=16, height=16, offset=0;
    Memory *memory=&::memory;
    unsigned references=1;
    void retain() {references++;}
    void release() {assert(references>1);references--;}
    uintptr_t kernelAddress() {return 0x200000;}
} surface;
#define OSSafeReleaseNULL(s) do {if(s){s->release();s=nullptr;}} while(0)
static SweetSurface *sweet_surface_copy(uint32_t id) {
    if(id!=1)return nullptr;
    surface.retain();return &surface;
}
static int lookup=-1, mapped=0, blit=0;
static unsigned maps=0, presents=0, stride=0;
static int sweet_gpu_surface_slot(uint64_t) {return lookup;}
static int sweet_gpu_map_surface(uint64_t, const uint64_t *pages, uint32_t count, uint32_t page) {
    maps++;assert(page==PAGE_SIZE && count==1 && pages[0]==memory.physical);return mapped;
}
static void sweet_gpu_panel_stride(uint32_t row) {stride=row;}
[[maybe_unused]] static int qcom_usb_debug_framebuffer_stride(uint32_t row) {
    assert(row==4352);return 1;
}
static int sweet_gpu_present(int, uintptr_t, uint32_t, uint32_t, uint32_t, uint32_t,
                             uint32_t row, uint32_t corner, uint32_t *x, uint32_t *y,
                             uint32_t *w, uint32_t *h) {
    presents++;assert(row==4352 && corner==0);*x=0;*y=31;*w=1080;*h=2338;return blit;
}
static bool gpu_fallback(unsigned, const char *) {return false;}
static uint32_t get32(const uint8_t *p, size_t offset) {uint32_t v;memcpy(&v,p+offset,4);return v;}
static void put32(uint8_t *p, size_t offset, uint32_t v) {memcpy(p+offset,&v,4);}
static void IOLockLock(void *) {}
static void IOLockUnlock(void *) {}
static void IOLog(const char *,...) {}
static int sweet_display_fit_x, sweet_display_fit_y, sweet_display_fit_w, sweet_display_fit_h;
static uint8_t pixels[4352*2];
struct AppleCLCD {
    SweetSurface *fSurface=nullptr, *fGPUOwners[8]={};
    unsigned fGPUOwnerCount=0, fRowBytes=4320, fHeight=2;
    uintptr_t fPixels=(uintptr_t)pixels;
    void *fLock=nullptr;
    bool fGPU=false;
    bool presentGPU(const uint8_t *);
};
''' + presenter + "\nusing IOFixed=int32_t;\nstatic void touch(int x,int y,int &nx,int &ny) {\n" + touch + r'''
}
static void reset(uint8_t *record) {
    memory=Memory{};surface=SweetSurface{};lookup=-1;mapped=blit=0;maps=presents=stride=0;
    memset(record,0,0x46c);put32(record,0x104,1);put32(record,0x54,1);
    for(unsigned offset:{0x64u,0xc4u}){put32(record,offset+8,16);put32(record,offset+12,16);}
}
int main() {
    uint8_t rec[0x46c];
    reset(rec);AppleCLCD good;
    assert(good.presentGPU(rec));
    assert(good.fGPU && good.fRowBytes==4352 && stride==4352 && maps==1 && presents==1);
    assert(memory.preparations==1 && memory.completions==0 && surface.references==2);
    assert(good.fGPUOwnerCount==1 && good.fGPUOwners[0]==&surface);
    assert(sweet_display_fit_w==1080 && sweet_display_fit_h==2338 && sweet_display_fit_y==31);
    int nx=0,ny=0;touch(540,1200,nx,ny);assert(nx==32768 && ny==32768);
    touch(0,0,nx,ny);assert(nx==0 && ny==0);
    touch(2000,3000,nx,ny);assert(nx==65535 && ny==65535);
    sweet_display_fit_w=0;nx=123;ny=456;touch(10,10,nx,ny);assert(nx==123 && ny==456);
    lookup=0;assert(good.presentGPU(rec));
    assert(memory.preparations==1 && good.fGPUOwnerCount==1 && surface.references==2);
    reset(rec);AppleCLCD format;surface.bytesPerElement=8;
    assert(!format.presentGPU(rec) && !memory.preparations && !maps && surface.references==1);
    reset(rec);AppleCLCD partial;put32(rec,0x64,1);
    assert(!partial.presentGPU(rec) && !memory.preparations && !maps && surface.references==1);
    reset(rec);AppleCLCD cap;cap.fGPUOwnerCount=8;
    assert(!cap.presentGPU(rec) && !memory.preparations && !maps && surface.references==1);
    reset(rec);AppleCLCD prepare;memory.result=-1;
    assert(!prepare.presentGPU(rec) && !memory.completions && !maps && surface.references==1);
    reset(rec);AppleCLCD alignment;memory.physical++;
    assert(!alignment.presentGPU(rec) && memory.completions==1 && !maps && surface.references==1);
    reset(rec);AppleCLCD oversized;memory.length=uint64_t(PAGE_SIZE)*1025;
    assert(!oversized.presentGPU(rec) && memory.completions==1 && !maps && surface.references==1);
    reset(rec);AppleCLCD mapping;mapped=-1;
    assert(!mapping.presentGPU(rec) && memory.completions==1 && maps==1 && !presents && surface.references==1);
    reset(rec);AppleCLCD submission;blit=-1;
    assert(!submission.presentGPU(rec) && submission.fGPUOwnerCount==1 && surface.references==2);
    assert(!memory.completions);
}
'''
        source = "#include <initializer_list>\n" + source
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "display.cc").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined",
                            str(path / "display.cc"), "-o", str(path / "display")], check=True)
            subprocess.run([str(path / "display")], check=True)


if __name__ == "__main__":
    unittest.main()
