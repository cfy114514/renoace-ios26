import importlib.util
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gpu", ROOT / "tools/prepare_renoace_gpu.py")
gpu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gpu)
spec = importlib.util.spec_from_file_location("profile", ROOT / "tools/derive_renoace_profile.py")
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)


class MemoryTests(unittest.TestCase):
    def test_fdt_header_reservations_are_read_and_invalid_extents_rejected(self):
        blob = bytearray(struct.pack(">10I", 0xd00dfeed, 88, 0, 0, 40, 17, 16, 0, 0, 0))
        blob += struct.pack(">6Q", 0xac070000, 0x130000, 0x180004000, 0x10000000, 0, 0)
        entries = profile.boot_reservations(blob)
        self.assertEqual(entries[1]["ranges"], [{"address": "0x180004000", "size": "0x10000000"}])
        for invalid in (blob[:39], blob[:-1], blob[:40] + struct.pack(">6Q", 1, 0, 0, 0, 0, 0),
                        blob[:40] + struct.pack(">6Q", (1 << 64)-1, 2, 0, 0, 0, 0),
                        blob[:40] + struct.pack(">6Q", 1, 1, 2, 1, 3, 1)):
            with self.assertRaises(ValueError):
                profile.boot_reservations(invalid)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_reserved_pages_keep_arm64_indices_and_never_reach_free_queues(self):
        resident = ROOT / "out/community-pclm10/xnu-gpu/osfmk/vm/vm_resident.c"
        if not resident.is_file():
            self.skipTest("requires prepared XNU")
        text = resident.read_text()
        init = text[text.index("void\nvm_page_init("):
                    text.index("static vm_page_t\nvm_page_grab_fictitious_common(")]
        release = text[text.index("void\nvm_page_release_startup("):
                       text.index("boolean_t\nvm_page_wait(")]
        source = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
typedef unsigned ppnum_t, uint_t; typedef int boolean_t;
typedef uint64_t vm_object_offset_t;
typedef struct page { uint64_t vmp_offset; unsigned vmp_busy, vmp_lopage, vmp_q_state, vmp_error, phys; } *vm_page_t;
typedef void *vm_page_queue_t;
#define PAGE_SHIFT 14
#define TRUE 1
#define FALSE 0
#define VM_PAGE_NOT_ON_Q 0
#define VM_PAGE_ON_FREE_LOPAGE_Q 1
#define VM_PAGE_ON_FREE_Q 2
static vm_page_t pages; static ppnum_t first;
static unsigned entered, vm_lopage_free_count, vm_lopage_free_limit, max_valid_low_ppnum, vm_page_free_count;
static char vm_lopage_queue_free;
static struct { char qhead; } vm_page_queue_free[64];
bool pmap_is_bad_ram(ppnum_t ppn);
#define VM_PAGE_SET_PHYS_PAGE(m,p) do { assert((p)==first+(unsigned)((m)-pages)); (m)->phys=(p); } while(0)
#define VM_PAGE_GET_PHYS_PAGE(m) ((m)->phys)
#define VM_PAGE_GET_COLOR(m) ((m)->phys&63)
#define VMP_ERROR_GET(m) ((m)->vmp_error)
static void enter(vm_page_t m) { assert(!m->vmp_error && !pmap_is_bad_ram(m->phys)); ++entered; }
#define vm_page_queue_enter(q,m,f) do { (void)(q); enter(m); } while(0)
#define vm_page_queue_enter_first(q,m,f) vm_page_queue_enter(q,m,f)
#define vm_page_queue_enter_clump(q,m) vm_page_queue_enter(q,m,ignored)
''' + gpu.BAD_RAM + init + release + r'''
int main(void) {
    const ppnum_t start = 0x180000000ULL >> PAGE_SHIFT, end = 0x190004000ULL >> PAGE_SHIFT;
    first = start-2; unsigned n = end-start+4;
    pages = calloc(n,sizeof(*pages)); assert(pages);
    unsigned reserved = 0;
    for (unsigned i=0;i<n;++i) {
        vm_page_init(&pages[i],first+i,0);
        reserved += pages[i].vmp_error;
        vm_page_release_startup(&pages[i]);
    }
    assert(reserved == 16385 && entered == 4 && vm_page_free_count == 4);
    assert(!pmap_is_bad_ram(UINT32_MAX) && !pmap_is_bad_ram(0));
    free(pages); return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "pages.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "pages.c"),
                            "-o", str(path / "pages")], check=True)
            subprocess.run([str(path / "pages")], check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_early_panic_tees_to_usb_before_reset_and_preserves_the_arguments(self):
        early = ROOT / "out/community-pclm10/xnu-gpu/osfmk/arm64/sweet_early.c"
        if not early.is_file():
            self.skipTest("requires prepared XNU early console")
        text = early.read_text()
        first = text.index("void\nsweet_early_panic(")
        last = text.index("void\nsweet_early_relocate(", first)
        function = text[first:last].replace('__asm__ volatile("dsb sy" ::: "memory");', "(void)0;")
        source = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define XNU_QCOM_USB_DEBUG 1
static unsigned early_disabled, early_panicking, drained, reset;
static volatile uint32_t *early_imem;
static char usb[512], screen[512]; static size_t nusb, nscreen;
static void sweet_early_putc(char c) { if (!early_disabled) screen[nscreen++] = c; }
size_t qcom_usb_debug_enqueue(const void *p, size_t n) {
    assert(n == 1 && nusb < sizeof(usb)-1); usb[nusb++] = *(const char *)p; return n;
}
void qcom_usb_debug_panic_drain(void) { assert(nusb && usb[nusb-1]=='\n'); ++drained; }
static void pclm10_early_panic_reset(volatile uint32_t *imem) {
    assert(imem == early_imem && drained); ++reset;
}
static void _doprnt(const char *fmt, va_list *args, void (*putc_fn)(char), int base) {
    char buffer[128]; assert(base == 16);
    int n = vsnprintf(buffer,sizeof(buffer),fmt,*args);
    assert(n >= 0 && (size_t)n < sizeof(buffer));
    for (int i=0;i<n;++i) putc_fn(buffer[i]);
}
''' + gpu.PANIC_PUTC + function + r'''
static void invoke(const char *fmt, ...) {
    va_list args; va_start(args,fmt);
    sweet_early_panic(fmt,&args);
    char again[128]; vsnprintf(again,sizeof(again),fmt,args); va_end(args);
    assert(!strcmp(again,"fault 42"));
}
int main(void) {
    invoke("fault %d",42);
    assert(!strcmp(usb,"\nSWEET EARLY PANIC: fault 42\n") && !strcmp(screen,usb));
    assert(drained==1 && reset==1);
    invoke("fault %d",42); assert(drained==1 && reset==1);
    early_panicking=0; early_disabled=1; nusb=0; memset(usb,0,sizeof(usb));
    invoke("fault %d",42); assert(strstr(usb,"fault 42") && drained==2 && reset==1);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "panic.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "panic.c"),
                            "-o", str(path / "panic")], check=True)
            subprocess.run([str(path / "panic")], check=True)

    def test_own_ram_map_reservations_are_covered_by_the_allocator_exclusion(self):
        hardware = json.loads((ROOT / "device/renoace/hardware.json").read_text())
        banks = sorted((int(bank["address"], 16), int(bank["size"], 16))
                       for bank in hardware["memory"]["banks"])
        self.assertIn((0xc0000000, 0xc0000000), banks)
        self.assertIn((0x180000000, 0x100000000), banks)
        self.assertEqual(gpu.GPU_BASE + 512 * 1024 * 1024, 0x280000000)
        ramoops, = [row for row in hardware["memory"]["reservations"] if "ramoops" in row["node"]]
        self.assertEqual(gpu.PANIC_BASE, int(ramoops["ranges"][0]["address"], 16))
        self.assertGreaterEqual(int(ramoops["ranges"][0]["size"], 16), 0x100000)
        self.assertLessEqual(gpu.PANIC_BASE + 0x100000, 0xc0000000)
        for reservation in hardware["memory"]["reservations"]:
            for interval in reservation["ranges"]:
                first, size = (int(interval[key], 16) for key in ("address", "size"))
                if first < 0x280000000 and first + size > 0xc0000000:
                    self.assertGreaterEqual(first, gpu.BOOT_RESERVE_FIRST, reservation["node"])
                    self.assertLessEqual(first + size, gpu.BOOT_RESERVE_END, reservation["node"])
        self.assertTrue(any(row["node"].startswith("<fdt-reserve-map:")
                            for row in hardware["memory"]["reservations"]))

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_actual_expansion_and_limit_helpers_with_bounds_and_older_adts(self):
        source = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
typedef void *DTEntry;
enum { kSuccess = 0 };
struct boot_args { uint64_t physBase, memSize, memSizeActual; };
static uint32_t requested;
static uint64_t region[2] = {0xb7e00000ULL, 0x100000ULL};
static unsigned region_size = 16;
static int missing;
static int PE_parse_boot_argn(const char *s, void *p, size_t n) {
    (void)s; assert(n == sizeof(requested)); *(uint32_t *)p = requested; return 1;
}
static int SecureDTLookupEntry(void *root, const char *path, DTEntry *entry) {
    (void)root; (void)path; *entry = NULL; return missing;
}
static int SecureDTGetProperty(DTEntry entry, const char *name, const void **p, unsigned *n) {
    (void)entry; (void)name; *p = region; *n = region_size; return 0;
}
static void expand(struct boot_args *args) {
''' + gpu.RAM_EXPANSION + "\n}\n" + gpu.MEMLIMIT_HELPER + r'''
int main(void) {
    struct boot_args original = {0xc4800000ULL, 768ULL<<20, 768ULL<<20}, args;
    requested = 8192; args = original; expand(&args);
    assert(args.memSize == 6584ULL<<20 && args.memSizeActual == args.memSize);
    assert(args.physBase + args.memSize == 0x260000000ULL);
    requested = 2816; args = original; expand(&args); assert(args.memSize == 2816ULL<<20);
    requested = 512; args = original; expand(&args); assert(args.memSize == original.memSize);
    for (unsigned i = 0; i < 3; ++i) {
        requested = (uint32_t[]){0,511,8193}[i]; args = original;
        expand(&args); assert(args.memSize == original.memSize);
    }
    requested = 8192;
    for (unsigned i = 0; i < 3; ++i) {
        args = original; args.physBase = (uint64_t[]){0x80000000ULL,0x260000000ULL,UINT64_MAX}[i];
        expand(&args); assert(args.memSize == original.memSize);
    }
    region[0] = 0x17e000000ULL; args = original; expand(&args);
    assert(args.physBase + args.memSize == region[0]);
    region[0] = 0xb7e00000ULL;
    for (unsigned i = 0; i < 2; ++i) {
        args = original; missing = i; region_size = i ? 16 : 8; expand(&args);
        assert(args.physBase + args.memSize == 0x17e000000ULL);
    }
    args = original; args.physBase = 0x200000000ULL; expand(&args);
    assert(args.memSize == original.memSize);
    assert(pclm10_memlimit_mb(-1) == -1 && pclm10_memlimit_mb(0) == 0);
    assert(pclm10_memlimit_mb(64) == 2048 && pclm10_memlimit_mb(768) == 2048);
    assert(pclm10_memlimit_mb(2048) == 2048 && pclm10_memlimit_mb(7777) == 7777);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "memory.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "memory.c"),
                            "-o", str(path / "memory")], check=True)
            subprocess.run([str(path / "memory")], check=True)


if __name__ == "__main__":
    unittest.main()
