#!/usr/bin/env python3
"""Add pinned A640 and opt-in WLAN interfaces to the PCLM10 iOS16 kernel."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile


COMMUNITY_SHA = "4e9214d6571c670d73e73478fbfb4cf58624d0e8"
FLAME_SHA = "745c4341af86089efb0df851fa8a27fb8face624"
GPU_BASE = 0x260000000
PANIC_BASE = 0xB7E00000
BOOT_RESERVE_FIRST = 0x180000000
BOOT_RESERVE_END = 0x190004000
BAD_RAM = '''bool
pmap_is_bad_ram(ppnum_t ppn)
{
\tconst uint64_t pa = (uint64_t)ppn << PAGE_SHIFT;
\t/* shortcut: retain the ABL initrd until its ownership handoff is proven. */
\treturn pa >= 0x180000000ULL && pa < 0x190004000ULL;
}
'''
RAM_EXPANSION = '''\t{
\t\tuint32_t pclm10_ram_mb = 0;
\t\tif (PE_parse_boot_argn("pclm10-ram-mb", &pclm10_ram_mb, sizeof(pclm10_ram_mb)) &&
\t\t    pclm10_ram_mb >= 512 && pclm10_ram_mb <= 8192 &&
\t\t    args->physBase >= 0xc0000000ULL && args->physBase < 0x260000000ULL) {
\t\t\tuint64_t new_sz = (uint64_t)pclm10_ram_mb << 20;
\t\t\tuint64_t top_limit = 0x17E000000ULL;
\t\t\tDTEntry pram;
\t\t\tconst uint64_t *region;
\t\t\tunsigned int region_size;
\t\t\t/* Older ADTs still put their panic buffer inside the added RAM. */
\t\t\tif (SecureDTLookupEntry(NULL, "/pram", &pram) == kSuccess &&
\t\t\t    SecureDTGetProperty(pram, "reg", (const void **)&region, &region_size) == kSuccess &&
\t\t\t    region_size == 16 && region[0] == 0xb7e00000ULL && region[1] == 0x100000ULL) {
\t\t\t\ttop_limit = 0x260000000ULL;
\t\t\t}
\t\t\tif (args->physBase >= top_limit) {
\t\t\t\tnew_sz = 0;
\t\t\t} else if (new_sz > top_limit - args->physBase) {
\t\t\t\tnew_sz = (top_limit - args->physBase) & ~0x1fffffULL;
\t\t\t}
\t\t\tif (new_sz > args->memSize) {
\t\t\t\targs->memSize = new_sz;
\t\t\t\targs->memSizeActual = new_sz;
\t\t\t}
\t\t}
\t}
'''
MEMLIMIT_HELPER = '''static int
pclm10_memlimit_mb(int limit_mb)
{
\treturn limit_mb > 0 && limit_mb < 2048 ? 2048 : limit_mb;
}

'''
PANIC_PUTC = '''#if XNU_QCOM_USB_DEBUG
extern size_t qcom_usb_debug_enqueue(const void *, size_t);
extern void qcom_usb_debug_panic_drain(void);
#endif

static void
pclm10_panic_putc(char c)
{
\tsweet_early_putc(c);
#if XNU_QCOM_USB_DEBUG
\t(void)qcom_usb_debug_enqueue(&c, 1);
#endif
}

'''
DRIVER_FILES = (
    "bsd/dev/sweet_a6xx.c", "bsd/dev/sweet_a6xx.h", "bsd/dev/sweet_gpu.c",
    "bsd/dev/sweet_pmem.c", "bsd/dev/sweet_rpmh.c",
    "iokit/Kernel/arm/SweetAccelerator.cpp", "iokit/Kernel/arm/SweetGPUABI.h",
    "iokit/Kernel/arm/SweetDisplayMask.h",
    "bsd/dev/flame_sta.c", "bsd/dev/flame_wlan.c", "bsd/dev/redwood_apple80211.c",
    "bsd/dev/redwood_net.c", "bsd/dev/redwood_sta.c", "bsd/sys/flame_wlan.h",
    "bsd/sys/redwood_input.h", "bsd/sys/redwood_net.h", "bsd/sys/redwood_sta.h",
    "iokit/Kernel/IOService.cpp", "iokit/Kernel/IOStartIOKit.cpp",
    "iokit/Kernel/arm/MiniIONetworkStack.cpp", "iokit/Kernel/arm/RedwoodWLAN.cpp",
    "iokit/Kernel/arm/SweetKeyStore.cpp",
)


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"expected one exact anchor in {path}: {old[:100]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


SELF_TEST = r'''
/* Only owned pool memory is touched; neither the panel nor an application's buffers are used. */
static int
pclm10_gpu_selftest(void)
{
	const uint64_t src = A6_OFF_FREE, dst = A6_OFF_FREE + 0x4000, iboff = A6_OFF_FREE + 0x8000;
	uint32_t pixels[256], result[256], ib[A6_BLIT_MAX_DW];
	const uint32_t sentinel = 0x50434c4d;
	uint64_t target = a6_pool_va(dst);
	uint32_t write[] = { a6_pkt7(A6_CP_MEM_WRITE, 3), (uint32_t)target, (uint32_t)(target >> 32), sentinel };
	a6_write(a6_pool_pa(&gpu, iboff), write, sizeof(write));
	int rc = a6_submit_ib(&gpu, a6_pool_va(iboff), sizeof(write) / sizeof(write[0]), 1000);
	a6_read(a6_pool_pa(&gpu, dst), result, sizeof(uint32_t));
	if (rc || result[0] != sentinel) {
		a6_log("PCLM10 GPU SELFTEST: CP_MEM_WRITE FAIL rc=%d got=%x\n", rc, result[0]);
		return -1;
	}
	a6_log("PCLM10 GPU SELFTEST: CP_MEM_WRITE PASS fence=%u\n", gpu.fence);
	for (unsigned i = 0; i < 256; i++) {
		pixels[i] = 0xff000000u | (i << 16) | ((255u - i) << 8) | (i ^ 0x5au);
	}
	bzero(result, sizeof(result));
	a6_write(a6_pool_pa(&gpu, src), pixels, sizeof(pixels));
	a6_write(a6_pool_pa(&gpu, dst), result, sizeof(result));
	struct a6_blit blit = {
		.src_iova = a6_pool_va(src), .src_w = 16, .src_h = 16, .src_pitch = 64,
		.sw = 16, .sh = 16, .dst_iova = target, .dst_pitch = 64, .dw = 16, .dh = 16,
	};
	uint32_t count = a6_blit_ib(&gpu, &blit, ib);
	if (!count || count > A6_BLIT_MAX_DW) {
		return -1;
	}
	a6_write(a6_pool_pa(&gpu, iboff), ib, count * sizeof(uint32_t));
	rc = a6_submit_ib(&gpu, a6_pool_va(iboff), count, 1000);
	a6_read(a6_pool_pa(&gpu, dst), result, sizeof(result));
	if (rc || memcmp(pixels, result, sizeof(pixels))) {
		a6_log("PCLM10 GPU SELFTEST: BLIT FAIL rc=%d first=%x expected=%x\n", rc, result[0], pixels[0]);
		return -1;
	}
	a6_log("PCLM10 GPU SELFTEST: BLIT PASS pixels=256 fence=%u\n", gpu.fence);
	return 0;
}

'''


def apply_board(xnu):
    replace(xnu / "bsd/dev/sweet_a6xx.h", "#define A6_FB_PA\t\t0x9c400000ull",
            "#define A6_FB_PA\t\t0x9d000000ull")
    replace(xnu / "bsd/dev/sweet_a6xx.h", "#define A6_FB_SIZE\t\t0xa00000ull\t/* mapped for the GPU: 5 x 2 MB */",
            "#define A6_FB_SIZE\t\t0x1000000ull\t/* PCLM10 framebuffer reservation */")
    replace(xnu / "bsd/dev/sweet_a6xx.c", "#define ZAP_REGION\t0x9a915000ull",
            "#define ZAP_REGION\t0x99515000ull")
    gpu = xnu / "bsd/dev/sweet_gpu.c"
    replace(gpu, "#define PANEL_H         2280", "#define PANEL_H         2400")
    replace(gpu,
            "\t{ 0xc4000000ULL, 0x1c000000ULL },       /* 448 MB (the first 64 MB left to ABL's ramdisk) */\n"
            "\t{ 0xe1000000ULL, 0x1f000000ULL },       /* 496 MB */",
            "\t{ 0x180000000ULL, 0x20000000ULL },      /* PCLM10 bank 2; outside the 2816 MiB XNU window */")
    replace(gpu,
            "test v2test). v2 buffers come from HLOS RAM below 4 GB that XNU never maps instead (the flame memory\n"
            " * node is <0xc0000000 0x140000000>; XNU takes 4 GB up; the boot ramdisk at 0xc0000000 is dead once the\n"
            " * shim has jumped; phone/wifi's radio uses 0xe0000000-0xe1000000). Units of 16 KB (a CPU page).",
            "test v2test). PCLM10 v2 buffers use 512 MiB of measured bank 2 at 0x180000000, outside XNU's\n"
            " * 2816 MiB window ending below 0x174800000 and outside the panic/pstore reservations.\n"
            " * Reject bring-up if XNU owns this pool. Units of 16 KB (a CPU page).")
    replace(gpu, "static void\ngpu_thread(", SELF_TEST + "static void\ngpu_thread(")
    replace(gpu, "\t\ta6_unmap_high(&gpu);\n\t\tgpu_ready = true;",
            "\t\ta6_unmap_high(&gpu);\n\t\trc = pclm10_gpu_selftest();\n\t\tgpu_ready = rc == 0;")
    # An expanded XNU memory window must never acquire the write-combined external pool.
    replace(gpu, "\tvm_offset_t va = 0;\n\tif (kmem_alloc_contig",
            "\tif (pmap_valid_address(0x180000000ULL) || pmap_valid_address(0x19fffffffULL)) {\n"
            "\t\ta6_log(\"PCLM10 GPU: external pool overlaps managed RAM; refusing bring-up\\n\");\n\t\treturn;\n\t}\n"
            "\tvm_offset_t va = 0;\n\tif (kmem_alloc_contig")
    replace(xnu / "bsd/dev/sweet_pmem.c", "\tuint32_t on = 1;", "\tuint32_t on = 0;")
    # WLAN host-memory descriptors carry 32-bit physical addresses.
    replace(xnu / "bsd/dev/sweet_pmem.c",
            "kmem_alloc_contig(kernel_map, &va, size, PAGE_MASK, 0, (ppnum_t)(atop_64(align) - 1)",
            "kmem_alloc_contig(kernel_map, &va, size, PAGE_MASK, (ppnum_t)atop_64(0xffffffffULL), (ppnum_t)(atop_64(align) - 1)")
    replace(xnu / "bsd/dev/sweet_pmem.c", "\tif (!pn) {",
            "\tif (!pn || ptoa_64(pn) + size > 0x100000000ULL) {")
    replace(xnu / "bsd/dev/flame_wlan.c", "\tuint32_t on = 1;", "\tuint32_t on = 0;")
    files = xnu / "bsd/conf/files"
    replace(files, "bsd/dev/sweet_rpmh.c\t\t\tstandard",
            "bsd/dev/sweet_a6xx.c\t\t\tstandard\n"
            "bsd/dev/sweet_gpu.c\t\t\tstandard\n"
            "bsd/dev/sweet_pmem.c\t\t\tstandard\n"
            "bsd/dev/flame_sta.c\t\t\tstandard\n"
            "bsd/dev/flame_wlan.c\t\t\tstandard\n"
            "bsd/dev/redwood_apple80211.c\t\tstandard\n"
            "bsd/dev/redwood_net.c\t\t\tstandard\n"
            "bsd/dev/redwood_sta.c\t\t\tstandard\n"
            "bsd/dev/sweet_rpmh.c\t\t\tstandard")
    ufs = xnu / "bsd/dev/sweet_ufs.c"
    replace(ufs, "extern void sweet_keys_init(void);",
            "extern void sweet_gpu_init(void);\nextern void sweet_pmem_init(void);\n"
            "extern void flame_wlan_init(void);\nextern void sweet_keys_init(void);")
    replace(ufs, "\tsweet_sample_start();\n",
            "\tsweet_sample_start();\n\tsweet_pmem_init();\n\tflame_wlan_init();\n\tsweet_gpu_init();\n")
    replace(xnu / "iokit/conf/files.arm64",
            "iokit/Kernel/arm/SweetBattery.cpp                                optional iokitcpp",
            "iokit/Kernel/arm/SweetBattery.cpp                                optional iokitcpp\n"
            "iokit/Kernel/arm/SweetAccelerator.cpp                            optional iokitcpp\n"
            "iokit/Kernel/arm/RedwoodWLAN.cpp                                 optional iokitcpp\n"
            "iokit/Kernel/arm/MiniIONetworkStack.cpp                          optional iokitcpp")
    config = xnu / "iokit/KernelConfigTables.cpp"
    replace(config, "    \"     'IOMatchCategory' = SweetBattery;\"\n    \"   },\"",
            "    \"     'IOMatchCategory' = SweetBattery;\"\n    \"   },\"\n"
            "    \"   {\"\n    \"     'IOClass' = SweetAccelerator;\"\n"
            "    \"     'IOProviderClass' = IOResources;\"\n"
            "    \"     'IOMatchCategory' = SweetAccelerator;\"\n    \"   },\"")
    replace(xnu / "makedefs/MakeInc.def",
            "MACHINE_FLAGS_ARM64_SWEET = -DARM64_BOARD_CONFIG_SWEET                -march=armv8.2-a+crypto",
            "MACHINE_FLAGS_ARM64_SWEET = -DARM64_BOARD_CONFIG_SWEET                -mcpu=cortex-a55+crypto")
    replace(xnu / "osfmk/arm/pmap/pmap.c",
            "flush_dcache((vm_offset_t) (pp << PAGE_SHIFT), PAGE_SIZE, TRUE);",
            "flush_dcache((vm_offset_t) ptoa(pp), PAGE_SIZE, TRUE);")
    apply_memory(xnu)


def apply_display(xnu, flame):
    """Keep the board framebuffer and reuse the pinned upstream GPU presenter."""
    name = "iokit/Kernel/arm/SweetFramebuffer.cpp"
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary)
        subprocess.run(["git", "init", "-q", str(stage)], check=True)
        for patch in sorted((flame / "xnu/patches").glob("*.patch")):
            if ("+++ b/" + name).encode() in patch.read_bytes():
                subprocess.run(["git", "-C", str(stage), "apply", "--whitespace=nowarn",
                                "--include=" + name, str(patch.resolve())], check=True)
        source = (stage / name).read_text()
    declarations = source[source.index("/* bsd/dev/sweet_gpu.c:"):
                          source.index("#if defined(SWEET)")]
    fallback = source[source.index("static uint32_t sweet_fb_gpu_why_logged;"):
                      source.index("/*\n * One row of the CPU copy")]
    presenter = source[source.index("bool\nAppleCLCD::presentGPU("):
                       source.index("void\nAppleCLCD::present(const")]
    presenter = presenter.replace("fRowBytes, fCornerRadius,", "fRowBytes, 0,")
    presenter = presenter.replace(
        "s->elementHeight != 1 ||",
        "s->elementHeight != 1 || s->bytesPerElement != 4 || s->planeCount ||")
    presenter = presenter.replace(
        "\tuint64_t key =",
        "\tfor (uint32_t rect = 0; rect < 2; rect++) {\n"
        "\t\tconst uint8_t *r = rec + (rect ? 0xc4 : 0x64) + 16 * layer;\n"
        "\t\tif (get32(r, 0) || get32(r, 4) || get32(r, 8) != s->width ||\n"
        "\t\t    get32(r, 12) != s->height) {\n"
        "\t\t\ts->release(); return gpu_fallback(8, \"partial surface rectangle\");\n"
        "\t\t}\n\t}\n\tuint64_t key =")
    presenter = presenter.replace(
        "\t\t/* Wire the pages for the GPU (left wired: surfaces live as long as backboardd). */",
        "\t\t/* shortcut: retain eight wired swap surfaces per boot; retire by fence before increasing the cap. */\n"
        "\t\tif (fGPUOwnerCount == 8) {\n"
        "\t\t\ts->release(); return gpu_fallback(9, \"wired surface cap\");\n\t\t}")
    presenter = presenter.replace(
        "\t\tif (!ok) {\n\t\t\ts->release();",
        "\t\tif (!ok) {\n\t\t\ts->memory->complete();\n\t\t\ts->release();")
    presenter = presenter.replace(
        "\t\tslot = sweet_gpu_map_surface(key, pages, n, PAGE_SIZE);",
        "\t\tslot = sweet_gpu_map_surface(key, pages, n, PAGE_SIZE);\n"
        "\t\tif (slot < 0) s->memory->complete();\n"
        "\t\telse { s->retain(); fGPUOwners[fGPUOwnerCount++] = s; }")
    path = xnu / name
    replace(path, 'extern "C" int sweet_console_muted;',
            declarations + '\nextern "C" int sweet_console_muted;')
    replace(path, "\tbool          fPowerOff;",
            "\tbool          fGPU;\n\tSweetSurface *fGPUOwners[8];\n"
            "\tuint32_t      fGPUOwnerCount;\n\tbool          fPowerOff;")
    replace(path, "\tvoid present(const uint8_t *rec);",
            "\tvoid present(const uint8_t *rec);\n\tbool presentGPU(const uint8_t *rec);")
    replace(path, "\tfSurface = sweet_surface_create_physical(fPhys, fWidth, fHeight, fRowBytes, SWEET_FB_FORMAT_BGRA);",
            "\tint gpu = 0;\n\tPE_parse_boot_argn(\"sweetgpu\", &gpu, sizeof(gpu));\n"
            "\tuint32_t mapRowBytes = gpu && fRowBytes < SWEET_FB_GPU_ROWBYTES ? SWEET_FB_GPU_ROWBYTES : fRowBytes;\n"
            "\tfSurface = sweet_surface_create_physical(fPhys, fWidth, fHeight, mapRowBytes, SWEET_FB_FORMAT_BGRA);")
    replace(path, "void\nAppleCLCD::present(const", fallback + presenter + "void\nAppleCLCD::present(const")
    replace(path, "\tstatic uint32_t lut_x0[2048]",
            "\tif (sweet_gpu_ready() && presentGPU(rec)) return;\n"
            "\tsweet_display_fit_w = 0;\n"
            "\tsweet_display_fit_x = sweet_display_fit_y = sweet_display_fit_h = 0;\n\n"
            "\tstatic uint32_t lut_x0[2048]")
    hid = xnu / "iokit/Kernel/arm/hid/SweetHID.cpp"
    replace(hid, 'extern "C" uint64_t mach_absolute_time(void);',
            'extern "C" uint64_t mach_absolute_time(void);\n'
            'extern "C" { extern int sweet_display_fit_x, sweet_display_fit_y, sweet_display_fit_w, sweet_display_fit_h; }')
    replace(hid, "\tbool moved = down &&",
            "\tif (sweet_display_fit_w > 0 && sweet_display_fit_h > 0) {\n"
            "\t\tnx = (IOFixed)(((int64_t)(x - sweet_display_fit_x) * 65536) / sweet_display_fit_w);\n"
            "\t\tny = (IOFixed)(((int64_t)(y - sweet_display_fit_y) * 65536) / sweet_display_fit_h);\n"
            "\t\tnx = nx < 0 ? 0 : (nx > 65535 ? 65535 : nx);\n"
            "\t\tny = ny < 0 ? 0 : (ny > 65535 ? 65535 : ny);\n\t}\n"
            "\tbool moved = down &&")
    apply_frame_pacing(xnu)
    apply_present_snapshot(xnu)


def apply_present_snapshot(xnu):
    """Keep the serialized vsync path free of per-frame blocking allocations."""
    path = xnu / "iokit/Kernel/arm/SweetFramebuffer.cpp"
    replace(path, "\tbool          fDirty;",
            "\t/* The workloop serializes presents; swaps only write fPending. */\n"
            "\tuint8_t       fPresentRec[SWEET_FB_SWAP_REC_SIZE];\n"
            "\tbool          fDirty;")
    replace(path,
            "\t\trec = (uint8_t *)IOMallocData(SWEET_FB_SWAP_REC_SIZE);\n"
            "\t\tif (rec != NULL) {\n"
            "\t\t\tmemcpy(rec, fb->fPending, SWEET_FB_SWAP_REC_SIZE);\n"
            "\t\t\tfb->fDirty = false;\n"
            "\t\t}\n",
            "\t\trec = fb->fPresentRec;\n"
            "\t\tmemcpy(rec, fb->fPending, SWEET_FB_SWAP_REC_SIZE);\n"
            "\t\tfb->fDirty = false;\n")
    replace(path, "\t\tIOFreeData(rec, SWEET_FB_SWAP_REC_SIZE);\n", "")


def apply_frame_pacing(xnu):
    """Carry upstream's fixed deadlines and nonzero refresh period into the board display."""
    path = xnu / "iokit/Kernel/arm/SweetFramebuffer.cpp"
    replace(path, "sends (count, mach_absolute_time, 0)",
            "sends (count, mach_absolute_time, period)")
    replace(path, "\tuint64_t            fVsyncCount;",
            "\tuint64_t            fVsyncCount;\n"
            "\tuint64_t            fNextVsync, fVsyncAbs;\n"
            "\tuint64_t            fStatStart, fStatSwaps, fStatPresents, fStatPresentAbs;")
    replace(path, "static uint64_t sweet_fb_swap_count;\n", "")
    replace(path, "void\nAppleCLCD::vsyncFired(",
            "static uint64_t sweet_fb_swap_count;\n\nvoid\nAppleCLCD::vsyncFired(")
    replace(path, "\tuint64_t count = ++fb->fVsyncCount;\n",
            "\tuint64_t count = ++fb->fVsyncCount;\n"
            "\t/* Arm before the copy so its cost cannot stretch every refresh. */\n"
            "\tif (!fb->fVsyncAbs) {\n"
            "\t\tnanoseconds_to_absolutetime(SWEET_FB_VSYNC_US * 1000ULL, &fb->fVsyncAbs);\n"
            "\t\tfb->fNextVsync = fb->fStatStart = now;\n"
            "\t\tIOLog(\"PCLM10 DISPLAY: fixed deadlines, refresh period %llu ticks\\n\", fb->fVsyncAbs);\n"
            "\t}\n"
            "\tfb->fNextVsync += fb->fVsyncAbs;\n"
            "\tif (fb->fNextVsync <= now) fb->fNextVsync = now + fb->fVsyncAbs;\n"
            "\tsender->wakeAtTime(fb->fNextVsync);\n"
            "\tif ((count % 300) == 0) {\n"
            "\t\tuint64_t elapsed = 0, copy = 0, swaps = sweet_fb_swap_count - fb->fStatSwaps;\n"
            "\t\tabsolutetime_to_nanoseconds(now - fb->fStatStart, &elapsed);\n"
            "\t\tabsolutetime_to_nanoseconds(fb->fStatPresentAbs, &copy);\n"
            "\t\tif (swaps || fb->fStatPresents)\n"
            "\t\t\tIOLog(\"PCLM10 DISPLAY: window=%llu ms swaps=%llu presents=%llu copy-avg=%llu us\\n\",\n"
            "\t\t\t    elapsed / 1000000, swaps, fb->fStatPresents,\n"
            "\t\t\t    fb->fStatPresents ? copy / 1000 / fb->fStatPresents : 0);\n"
            "\t\tfb->fStatStart = now; fb->fStatSwaps = sweet_fb_swap_count;\n"
            "\t\tfb->fStatPresents = fb->fStatPresentAbs = 0;\n"
            "\t}\n"
            "\t/* CoreAnimation computes the next deadline from host time plus period. */\n"
            "\tuint64_t period = fb->fVsyncAbs;\n")
    replace(path, "\t\t(uint32_t)now, (uint32_t)(now >> 32),\n\t\t0, 0,",
            "\t\t(uint32_t)now, (uint32_t)(now >> 32),\n"
            "\t\t(uint32_t)period, (uint32_t)(period >> 32),")
    replace(path, "\t\tsender->setTimeoutUS(SWEET_FB_VSYNC_US);\n", "")
    replace(path, "\tsender->setTimeoutUS(SWEET_FB_VSYNC_US);\n", "")
    replace(path, "\t\tfb->present(rec);\n",
            "\t\tuint64_t began = mach_absolute_time();\n"
            "\t\tfb->present(rec);\n"
            "\t\tfb->fStatPresentAbs += mach_absolute_time() - began;\n"
            "\t\tfb->fStatPresents++;\n")


def apply_cpu_clock(xnu, flame):
    """Use the SM8150 OSM table, whose bases match PCLM10's captured live DT."""
    subprocess.run(["git", "-C", str(xnu), "apply", "--whitespace=nowarn",
                    "--include=bsd/dev/sweet_cpufreq.c",
                    str((flame / "xnu/patches/0086-flame-cpufreq.patch").resolve())], check=True)
    path = xnu / "bsd/dev/sweet_cpufreq.c"
    replace(path, "flame (SM8150) CPU frequency", "PCLM10 (SM8150-AC) CPU frequency")
    replace(path, "Boot-arg flamecpufreq: 0 leave as is, 1 (default) highest all-core\n"
            " * frequency, N > 1 the highest entry at or below N MHz.",
            "Boot-arg pclm10cpufreq: 0 leave as is, 1 highest all-core frequency,\n"
            " * N > 1 caps the hardware table at N MHz (default 1800).")
    replace(path, 'unsigned want = 1;', 'unsigned want = 1800;')
    replace(path, '"flamecpufreq"', '"pclm10cpufreq"')
    replace(path, '#define OSM_FREQ_REG',
            '#define OSM_CORE_DCVS_CTRL 0xbcu\n#define OSM_FREQ_REG')
    replace(path, '/* + 4 * core in cluster; core 0 drives the policy */',
            '/* desired LUT index, + 4 * cluster-local core */')
    replace(path, '\tuint32_t pa;\n',
            '\tuint32_t pa;\n\tunsigned cores;\n')
    replace(path, '{"pwrcl (A55 x4)", 0x18323000u}',
            '{"pwrcl (A55 x4)", 0x18323000u, 4}')
    replace(path, '{"perfcl (A76 x3)", 0x18325800u}',
            '{"perfcl (A76 x3)", 0x18325800u, 3}')
    replace(path, '{"perfpcl (A76 prime)", 0x18327800u}',
            '{"perfpcl (A76 prime)", 0x18327800u, 1}')
    replace(path, '\t\tuint32_t cur = osm_rd(base, OSM_DESIRED);',
            '\t\tprintf("SWEET CPUFREQ: %s pre CORE_DCVS_CTRL=0x%08x\\n",\n\t\t    osm_clusters[c].name, osm_rd(base, OSM_CORE_DCVS_CTRL));\n\t\tfor (unsigned core = 0; core < osm_clusters[c].cores; ++core)\n\t\t\tprintf("SWEET CPUFREQ: %s pre desired[%u]=%u\\n",\n\t\t\t    osm_clusters[c].name, core, osm_rd(base, OSM_DESIRED + 4u * core));\n\t\tuint32_t cur = osm_rd(base, OSM_DESIRED);')
    replace(xnu / "bsd/conf/files", "bsd/dev/sweet_rpmh.c\t\t\tstandard",
            "bsd/dev/sweet_cpufreq.c\t\t\tstandard\nbsd/dev/sweet_rpmh.c\t\t\tstandard")
    replace(xnu / "bsd/dev/sweet_ufs.c", "extern void sweet_sample_start(void);",
            "extern void sweet_cpufreq_init(void);\nextern void sweet_sample_start(void);")
    replace(xnu / "bsd/dev/sweet_ufs.c", "\tsweet_sample_start();\n",
            "\tsweet_sample_start();\n\tsweet_cpufreq_init();\n")


def apply_cpu_topology(xnu):
    # Pair this kernel with CPU0-3 E / CPU4-7 P in the actual boot ADT.
    patch = (Path(__file__).resolve().parents[1] /
             "device/renoace/kernel-builder/patches/pclm10-edge-fallback.patch")
    command = ["git", "-c", "core.autocrlf=input", "-c", "core.eol=lf",
               "-C", str(xnu), "apply", "--whitespace=error-all"]
    subprocess.run([*command, "--check", str(patch)], check=True)
    subprocess.run([*command, str(patch)], check=True)


def apply_battery(xnu):
    source = Path(__file__).resolve().parents[1] / "device/renoace/battery"
    destination = xnu / "iokit/Kernel/arm"
    if not destination.is_dir():
        raise ValueError("expected a prepared XNU iokit/Kernel/arm directory")
    for name in ("SweetBattery.cpp", "pclm10_battery_gpio.h", "pclm10_battery_gauge.h"):
        (destination / name).write_bytes((source / name).read_bytes())


def apply_usb_recovery(xnu):
    patches = Path(__file__).resolve().parents[1] / "device/renoace/kernel-builder/patches"
    # The board overlay can copy a Windows CRLF checkout into a Linux tree.
    for name in ("usb/Dwc3.c", "usb/Dwc3.h", "kernel/QcomXnuUsbDebug.c"):
        path = xnu / "pexpert/qcom_usb_debug" / name
        data = path.read_bytes()
        if b"\r\n" in data:
            path.write_bytes(data.replace(b"\r\n", b"\n"))
    command = ["git", "-c", "core.autocrlf=false", "-C", str(xnu),
               "apply", "--whitespace=error-all"]
    for name in ("pclm10-usb-error-recovery.patch", "pclm10-usb-control-replies.patch"):
        patch = patches / name
        subprocess.run([*command, "--check", str(patch)], check=True)
        subprocess.run([*command, str(patch)], check=True)


def apply_memory(xnu):
    arm = xnu / "osfmk/arm/arm_init.c"
    text = arm.read_text(encoding="utf-8")
    start = text.index('\t{\n\t\tuint32_t pclm10_ram_mb = 0;')
    end = text.index('\t{\n\t\t/*\n\t\t * Select the advertised kernel page size.', start)
    if "<= 2816" not in text[start:end] or "0x17E000000ULL" not in text[start:end]:
        raise ValueError("unexpected previous PCLM10 memory expansion")
    replace(arm, text[start:end], RAM_EXPANSION)
    gpu = xnu / "bsd/dev/sweet_gpu.c"
    replace(gpu,
            "\t{ 0x180000000ULL, 0x20000000ULL },      /* PCLM10 bank 2; outside the 2816 MiB XNU window */",
            "\t{ 0x260000000ULL, 0x20000000ULL },      /* Last 512 MiB; panic log uses own reserved ramoops. */")
    replace(gpu,
            "PCLM10 v2 buffers use 512 MiB of measured bank 2 at 0x180000000, outside XNU's\n"
            " * 2816 MiB window ending below 0x174800000 and outside the panic/pstore reservations.",
            "PCLM10 v2 buffers use 512 MiB at the top of measured bank 2; panic logging uses own ramoops.\n"
            " * XNU's expanded linear RAM window ends at the pool base, 0x260000000.")
    replace(gpu,
            "pmap_valid_address(0x180000000ULL) || pmap_valid_address(0x19fffffffULL)",
            "pmap_valid_address(0x260000000ULL) || pmap_valid_address(0x27fffffffULL)")
    task = xnu / "osfmk/kern/task.c"
    replace(task, "void\ntask_init(void)", MEMLIMIT_HELPER + "void\ntask_init(void)")
    replace(task, "\tif (max_task_footprint_mb != 0) {",
            "\tmax_task_footprint_mb = pclm10_memlimit_mb(max_task_footprint_mb);\n\n"
            "\tif (max_task_footprint_mb != 0) {")
    replace(task, "\tif (limit_mb == -1) {",
            "\tlimit_mb = pclm10_memlimit_mb(limit_mb);\n\tif (limit_mb == -1) {")
    replace(task,
            "\tret = ledger_get_limit(task->ledger, task_ledgers.phys_footprint, &old);",
            "\tnew_limit_mb = pclm10_memlimit_mb(new_limit_mb);\n"
            "\tret = ledger_get_limit(task->ledger, task_ledgers.phys_footprint, &old);")
    replace(task, "\tmax_footprint_mb = max_footprint >> 20;",
            "\tmax_footprint_mb = max_footprint >> 20;\n"
            "\tprintf(\"PCLM10 MEMLIMIT: pid=%d limit=%lld MiB warning=%d active=%d fatal=%d\\n\",\n"
            "\t    pid_from_task(task), (long long)max_footprint_mb, is_warning,\n"
            "\t    task_get_memlimit_is_active(task), task_get_memlimit_is_fatal(task));")
    status = xnu / "bsd/kern/kern_memorystatus.c"
    replace(status, "#define SET_ACTIVE_LIMITS_LOCKED(p, limit, is_fatal)",
            MEMLIMIT_HELPER + "#define SET_ACTIVE_LIMITS_LOCKED(p, limit, is_fatal)")
    for state in ("active", "inactive"):
        replace(status, f"(p)->p_memstat_memlimit_{state} = (limit);",
                f"(p)->p_memstat_memlimit_{state} = pclm10_memlimit_mb(limit);")
    apply_memory_diagnostics(xnu)
    apply_memory_reservations(xnu)


def apply_memory_diagnostics(xnu):
    gpu = xnu / "bsd/dev/sweet_gpu.c"
    for name, size in (("va", "A6_POOL_SIZE"), ("pva", "PT_EXTRA_SIZE")):
        replace(gpu, f"kmem_alloc_contig(kernel_map, &{name}, {size}, PAGE_MASK, 0,",
                f"kmem_alloc_contig(kernel_map, &{name}, {size}, PAGE_MASK, (ppnum_t)atop_64(0xffffffffULL),")
    replace(gpu, "\tflush_dcache64((addr64_t)va, (unsigned)A6_POOL_SIZE, FALSE);",
            "\ta6_log(\"bootstrap pool=0x%llx tables=0x%llx external=0x260000000\\n\", gpu.pool_pa, pt_pa);\n"
            "\tflush_dcache64((addr64_t)va, (unsigned)A6_POOL_SIZE, FALSE);")
    apply_early_panic(xnu)


def apply_early_panic(xnu):
    early = xnu / "osfmk/arm64/sweet_early.c"
    replace(early, "#include <stdint.h>", "#include <stdint.h>\n#include <stddef.h>")
    replace(early, "void\nsweet_early_panic(const char *fmt, va_list *args)",
            PANIC_PUTC + "void\nsweet_early_panic(const char *fmt, va_list *args)")
    replace(early, "if (early_disabled || early_panicking)", "if (early_panicking)")
    replace(early, '\tsweet_early_string("\\nSWEET EARLY PANIC: ");',
            '\tconst char *prefix = "\\nSWEET EARLY PANIC: ";\n'
            '\twhile (*prefix) pclm10_panic_putc(*prefix++);')
    replace(early, "_doprnt(fmt, &copy, sweet_early_putc, 16);",
            "_doprnt(fmt, &copy, pclm10_panic_putc, 16);")
    replace(early,
            "\tsweet_early_putc('\\n');\n\t__asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
            "\tpclm10_early_panic_reset(early_imem);",
            "\tpclm10_panic_putc('\\n');\n#if XNU_QCOM_USB_DEBUG\n"
            "\tqcom_usb_debug_panic_drain();\n#endif\n"
            "\t__asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
            "\tif (!early_disabled) pclm10_early_panic_reset(early_imem);")


def apply_memory_reservations(xnu):
    replace(xnu / "osfmk/arm/pmap/pmap.c",
            "bool\npmap_is_bad_ram(__unused ppnum_t ppn)\n{\n\treturn false;\n}\n",
            BAD_RAM)
    resident = xnu / "osfmk/vm/vm_resident.c"
    replace(resident, "\tmem->vmp_lopage = lopage;",
            "\tmem->vmp_lopage = lopage;\n"
            "\t/* ARM64's implicit ppnum indexing requires a descriptor even for reserved pages. */\n"
            "\tmem->vmp_error = pmap_is_bad_ram(phys_page);")
    replace(resident,
            "\tvm_page_queue_t queue_free;\n\n\tif (vm_lopage_free_count",
            "\tvm_page_queue_t queue_free;\n\n"
            "\tif (VMP_ERROR_GET(mem)) return;\n\n\tif (vm_lopage_free_count")
    replace(resident, "\t\tvm_page_init(&vm_pages[i], phys_page, FALSE);\n\t\tif (fill) {",
            "\t\tvm_page_init(&vm_pages[i], phys_page, FALSE);\n"
            "\t\tif (fill && !VMP_ERROR_GET(&vm_pages[i])) {")


def apply_network_privileges(xnu):
    source = (Path(__file__).resolve().parents[1] /
              "device/renoace/wifi/network-privileges.c").read_text().rstrip()
    path = xnu / "bsd/kern/sweet_amfi.c"
    anchor = "#define SWEET_PRIV_LOG_MAX      64"
    replace(path, anchor, source + "\n\n" + anchor)
    replace(path, "\tif (priv == PRIV_WORK_INTERVAL) {\n\t\treturn 0;\n\t}",
            "\tif (priv == PRIV_WORK_INTERVAL || !pclm10_network_priv_grant(priv)) {\n"
            "\t\treturn 0;\n\t}")
    replace(path, " * Grant that one; log the first denial of each other privilege per process.",
            " * Grant that compatibility right and signed platform networking entitlements;\n"
            " * log the first denial of each other privilege per process.")


def apply_surface_plane_abi(xnu):
    # iOS16's IOSurfaceClientGetBytesPerRowOfPlane reads plane + 0x10.
    replace(xnu / "iokit/Kernel/arm/SweetSurface.cpp",
            "\t\tput32(p, 0x08, pl->bytesPerRow);",
            "\t\tput32(p, 0x10, pl->bytesPerRow);")


def apply_surface_writer_sync(tree, target):
    if target not in ("xnu", "mesa"):
        raise ValueError(f"unknown surface writer patch target: {target}")
    patch = (Path(__file__).resolve().parents[1] /
             "references/ios-flame/phone/metal2/bridge/patches" /
             target / "0104-iosurface-writer-sync.patch")
    command = ["git", "-c", "core.autocrlf=input", "-c", "core.eol=lf",
               "-C", str(tree), "apply", "--whitespace=error-all"]
    if subprocess.run([*command, "--reverse", "--check", str(patch)],
                      capture_output=True).returncode != 0:
        subprocess.run([*command, "--check", str(patch)], check=True)
        subprocess.run([*command, str(patch)], check=True)
    return patch


def apply_wifi_link_events(xnu):
    """Report observed links once, whether wland or the station requested the join."""
    path = xnu / "bsd/dev/redwood_sta.c"
    replace(path, 'static LCK_MTX_DECLARE(sta_lock, &sta_lock_group);',
            'static LCK_MTX_DECLARE(sta_lock, &sta_lock_group);\n'
            '/* Never acquire this while holding sta_lock or the radio lock. */\n'
            'static LCK_MTX_DECLARE(sta_link_lock, &sta_lock_group);\n'
            'static bool sta_link_up, sta_leaving;')
    replace(path, "\t\t\tleave = true;\n", "\t\t\tleave = sta_leaving = true;\n")
    replace(path, "\t\tsta_calls = false;\n",
            "\t\tsta_calls = sta_leaving = false;\n")
    replace(path,
            "\t\t\tstruct redwood_sta_state *state = kalloc_data(sizeof(*state), Z_WAITOK | Z_ZERO);\n"
            "\t\t\tbool was_joined = false;\n\n"
            "\t\t\tif (state != NULL) {\n"
            "\t\t\t\tops->state(state);\n"
            "\t\t\t\twas_joined = state->phase == REDWOOD_STA_JOINED;\n"
            "\t\t\t\tkfree_data(state, sizeof(*state));\n"
            "\t\t\t}\n"
            "\t\t\terror = ops->power(power_on);\n"
            "\t\t\tif (!power_on && was_joined) {\n"
            "\t\t\t\tredwood_apple80211_event(REDWOOD_STA_LINK, 0);\n"
            "\t\t\t}",
            "\t\t\terror = ops->power(power_on);\n"
            "\t\t\tif (error == 0) {\n"
            "\t\t\t\tredwood_sta_link_changed(power_on ? 1 : 0);\n"
            "\t\t\t}")
    replace(path, "\t\t\tredwood_apple80211_event(REDWOOD_STA_LINK, 0);",
            "\t\t\tredwood_sta_link_changed(0);")
    replace(path, "\t\t\t\tredwood_apple80211_event(REDWOOD_STA_LINK, 1);",
            "\t\t\t\tredwood_sta_link_changed(1);")
    replace(path, "void\nredwood_sta_lost(int error)\n{\n"
            "\tredwood_apple80211_event(REDWOOD_STA_LINK, error != 0 ? error : ECONNRESET);\n}",
            """void
redwood_sta_link_changed(int status)
{
\tstruct redwood_sta_state state;
\tbool up = status == 1, on, leaving;

\t/* Serialize deduplication and delivery; event delivery re-enters sta_state. */
\tlck_mtx_lock(&sta_link_lock);
\tredwood_sta_state(&state);
\tlck_mtx_lock(&sta_lock);
\ton = sta_ops != NULL && sta_on;
\tleaving = asked_leave || sta_leaving || !on;
\tlck_mtx_unlock(&sta_lock);
\t/* A late request completion must not reverse a newer physical link change. */
\tif (up == (on && state.phase == REDWOOD_STA_JOINED) && up != sta_link_up) {
\t\tsta_link_up = up;
\t\tredwood_apple80211_event(REDWOOD_STA_LINK, !up && leaving ? 0 : status);
\t}
\tlck_mtx_unlock(&sta_link_lock);
}

void
redwood_sta_lost(int error)
{
\tredwood_sta_link_changed(error > 1 ? error : ECONNRESET);
}""")
    path = xnu / "bsd/sys/redwood_sta.h"
    replace(path, "void     redwood_sta_lost(int error);",
            "void     redwood_sta_link_changed(int status);                         /* LINK status; call outside radio locks */\n"
            "void     redwood_sta_lost(int error);")
    path = xnu / "bsd/dev/flame_sta.c"
    replace(path, """static int
sta_power(__unused bool on)
{
	return 0;                               /* the radio stays up with the modem */
}""",
            """static int
sta_power(bool on)
{
	return on ? 0 : flame_wlan_leave();      /* Keep the modem up; stop the station when Wi-Fi is off. */
}""")
    replace(path, "\tif (!up && sta_last_error == 0) {\n"
            "\t\tredwood_sta_lost(ECONNRESET);\n\t}",
            "\tredwood_sta_link_changed(up ? 1 : ECONNRESET);")
    replace(path, "\t\tif (state->bss.ssid_length == 0) {\n"
            "\t\t\t/* flame: wland joined by itself (its wlan.conf, before wifid asked): the network it reports */",
            "\t\t{\n"
            "\t\t\t/* Prefer the live FW_LINK BSS, including automatic reassociation after a manual join. */")


def prepare(xnu, community, flame, qud):
    for repo, pin in ((community, COMMUNITY_SHA), (flame, FLAME_SHA)):
        actual = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
        if actual != pin:
            raise ValueError(f"source pin mismatch: {repo}: {actual}")
    for patch in sorted((flame / "xnu/patches").glob("*.patch")):
        if int(patch.name[:4]) >= 89:
            subprocess.run(["git", "-C", str(xnu), "apply", "--whitespace=nowarn",
                            *["--include=" + name for name in DRIVER_FILES], str(patch)], check=True)
    subprocess.run([sys.executable, str(community / "scripts/apply-pclm10-sweet-overlay.py"),
                    "--xnu", str(xnu), "--qud-dir", str(qud), "--boot-reset-c",
                    str(community / "package/Pclm10BootReset.c")], check=True)
    apply_board(xnu)
    apply_battery(xnu)
    apply_usb_recovery(xnu)
    replace(xnu / "iokit/Kernel/arm/SweetKeyStore.cpp",
            '\t\targs->structureOutputDescriptor->writeBytes(0, buf, len);\n',
            '\t\tif (args->structureOutputDescriptor->writeBytes(0, buf, len) != len) {\n\t\t\treturn kIOReturnIOError;\n\t\t}\n')
    apply_surface_plane_abi(xnu)
    apply_surface_writer_sync(xnu, "xnu")
    apply_display(xnu, flame)
    apply_cpu_clock(xnu, flame)
    apply_cpu_topology(xnu)
    apply_network_privileges(xnu)
    apply_wifi_link_events(xnu)
    from prepare_renoace_ui import prepare as prepare_ui
    prepare_ui(xnu)
    print("PCLM10 A640 source prepared; runtime self-tests required before claiming GPU support")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("xnu", "community", "flame", "qud-dir"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    prepare(args.xnu, args.community, args.flame, args.qud_dir)


if __name__ == "__main__":
    main()
