#!/usr/bin/env python3
"""Add pinned A640 and opt-in WLAN interfaces to the PCLM10 iOS16 kernel."""
import argparse
from pathlib import Path
import subprocess
import sys


COMMUNITY_SHA = "4e9214d6571c670d73e73478fbfb4cf58624d0e8"
FLAME_SHA = "745c4341af86089efb0df851fa8a27fb8face624"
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
    print("PCLM10 A640 source prepared; runtime self-tests required before claiming GPU support")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("xnu", "community", "flame", "qud-dir"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    prepare(args.xnu, args.community, args.flame, args.qud_dir)


if __name__ == "__main__":
    main()
