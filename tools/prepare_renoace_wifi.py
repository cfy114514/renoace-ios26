#!/usr/bin/env python3
"""Prepare the pinned wland sources for PCLM10; never starts the radio."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess

from prepare_renoace_gpu import FLAME_SHA, replace


def prepare_firmware_reader(wland):
    reference = Path(__file__).resolve().parents[1] / "references/ios-flame/phone/wifi/wland.c"
    text = reference.read_text()
    first, last = text.index("static uint8_t *slurp("), text.index("\nstruct phdr {")
    replacement = (Path(__file__).resolve().parents[1] /
                   "device/renoace/wifi/firmware-reader.c").read_text().rstrip() + "\n"
    replace(wland, text[first:last], replacement)


def prepare_bringup_once(wland):
    guard = (Path(__file__).resolve().parents[1] /
             "device/renoace/wifi/bringup-once.c").read_text().rstrip()
    replace(wland, "int main(int argc, char **argv)", guard + "\n\nint main(int argc, char **argv)")
    replace(wland, "\tpm_init();", '''\tif (!strcmp(argv[1], "up-once")) {
\t\tif (argc != 3) return 2;
\t\tint claimed = pclm10_wifi_claim(argv[2]);
\t\tif (claimed <= 0) return claimed < 0 ? 1 : 0;
\t\tstruct memlimit_properties ml = { 2048, 0, 2048, 0 };
\t\tif (memorystatus_control(7, getpid(), 0, &ml, sizeof(ml))) {
\t\t\tfprintf(stderr, "PCLM10 WLAN: cannot set memory limit: %s\\n", strerror(errno));
\t\t\treturn 1;
\t\t}
\t}
\tpm_init();''')
    replace(wland, '\tif (!strcmp(c, "smem")) {',
            '\tif (!strcmp(c, "up-once")) {\n\t\treturn up(0);\n'
            '\t} else if (!strcmp(c, "smem")) {')


def prepare_link_state(bridge):
    # FW_LINK carries no RSSI/channel; the kernel snapshots the matching BSS before its link event.
    replace(bridge, "static void bridge_link(int up)",
            "static unsigned bridge_publish_bss(void);\n\nstatic void bridge_link(int up)")
    replace(bridge, "\tbridge_send(FW_LINK, &l, sizeof(l));",
            "\tif (up)\n\t\tbridge_publish_bss();\n\tbridge_send(FW_LINK, &l, sizeof(l));")
    replace(bridge, "/* what the scans heard (in the last minute), then SCAN_DONE */\n"
            "static void bridge_list(int32_t status)",
            "/* Publish measured BSS data without completing a pending scan. */\n"
            "static unsigned bridge_publish_bss(void)")
    replace(bridge, "\tbridge_status(FW_SCAN_DONE, status);",
            "\treturn n;\n}\n\nstatic void bridge_list(int32_t status)\n{\n"
            "\tunsigned n = bridge_publish_bss();\n\tbridge_status(FW_SCAN_DONE, status);")


def prepare_network_config(bridge):
    source = (Path(__file__).resolve().parents[1] /
              "device/renoace/wifi/network-config.c").read_text().rstrip()
    replace(bridge, '#include "bridge.h"', '#include "bridge.h"\n'
            'extern void pclm10_wifi_netstatus_once(void);\n' + source)
    replace(bridge, "\tbridge_send(FW_LINK, &l, sizeof(l));",
            "\tbridge_send(FW_LINK, &l, sizeof(l));\n"
            "\tif (up)\n\t\tpclm10_wifi_netstatus_once();")
    replace(bridge, "static int hello_sent;",
            "static int hello_sent, network_configured, network_attempts;\nstatic uint64_t network_retry;")
    replace(bridge, "\tfor (int n = 0; n < 32; n++) {",
            "\tif (hello_sent && !network_configured && network_attempts < 10 && link_ms() >= network_retry) {\n"
            "\t\tnetwork_attempts++;\n"
            "\t\tnetwork_configured = pclm10_wifi_network_config() == 0;\n"
            "\t\tnetwork_retry = link_ms() + 2000;\n\t}\n"
            "\tpclm10_wifi_nettest_poll();\n"
            "\tfor (int n = 0; n < 32; n++) {")


def prepare_network_test(wland):
    root = Path(__file__).resolve().parents[1]
    shutil.copyfile(root / "device/renoace/wifi/nettest.m", wland.with_name("pclm10-nettest.m"))
    shutil.copyfile(root / "device/renoace/wifi/browser-probe.c", wland.with_name("pclm10-browser-probe.c"))
    shutil.copyfile(root / "device/renoace/wifi/bootstrap-clock.c", wland.with_name("pclm10-bootstrap-clock.c"))
    shutil.copyfile(root / "device/renoace/wifi/safari-preferences.m", wland.with_name("pclm10-safari-preferences.m"))
    shutil.copyfile(root / "references/ios-flame/phone/tools/nettest.m", wland.with_name("nettest-upstream.m"))
    shutil.copyfile(root / "references/ios-flame/phone/tools/openapp.m", wland.with_name("openapp-upstream.m"))
    shutil.copyfile(root / "references/ios-flame/phone/tools/psx.c", wland.with_name("psx-upstream.c"))
    shutil.copyfile(root / "device/renoace/wifi/angle-probe.c", wland.with_name("pclm10-angle-probe.c"))
    shutil.copyfile(root / "references/ios-flame/phone/tools/openapp-ents.plist",
                    wland.with_name("pclm10-nettest-ents.plist"))
    replace(wland, "int main(int argc, char **argv)",
            "extern int pclm10_wifi_nettest(int argc, char **argv);\n"
            "extern int pclm10_wifi_netstatus(void);\n"
            "extern int pclm10_wifi_open_safari(void);\n\n"
            "extern int pclm10_wifi_safari_preferences(const char *mode);\n\n"
            "int main(int argc, char **argv)")
    replace(wland, "\tpm_init();",
            '\tif (!strcmp(argv[1], "net-status"))\n'
            "\t\treturn pclm10_wifi_netstatus();\n"
            '\tif (!strcmp(argv[1], "nettest") || !strcmp(argv[1], "net-clock"))\n'
            "\t\treturn pclm10_wifi_nettest(argc - 1, argv + 1);\n"
            '\tif (!strcmp(argv[1], "open-safari"))\n'
            "\t\treturn pclm10_wifi_open_safari();\n"
            '\tif (!strcmp(argv[1], "safari-gpu"))\n'
            "\t\treturn argc == 3 ? pclm10_wifi_safari_preferences(argv[2]) : 2;\n"
            "\tpm_init();")


def prepare_rmtfs_boot_identity(rmtfs):
    replace(rmtfs, """\tstruct timeval bt;
\tsize_t btl = sizeof(bt);
\tsysctlbyname("kern.boottime", &bt, &btl, NULL, 0);""",
            """\t/* The port has no wall clock; boottime can repeat across phone boots. */
\tchar boot_id[37] = {0}, cached_boot[37] = {0};
\tsize_t boot_len = sizeof(boot_id);
\tif (sysctlbyname("kern.bootsessionuuid", boot_id, &boot_len, NULL, 0) ||
\t    boot_len != sizeof(boot_id) || boot_id[36] || strlen(boot_id) != 36 ||
\t    strspn(boot_id, "0123456789abcdefABCDEF-") != 36) {
\t\tfprintf(stderr, "rmtfs: no valid boot session identity; refusing cached DMA\\n");
\t\treturn -1;
\t}""")
    replace(rmtfs, "\tlong long fb = 0;\n", "")
    replace(rmtfs, 'fscanf(f, "%lld %llx", &fb, &fpa)',
            'fscanf(f, "%36s %llx", cached_boot, &fpa)')
    replace(rmtfs, "if (fpa && fb == (long long)bt.tv_sec)",
            "if (fpa && !(fpa & 0xfff) && fpa <= 0x100000000ull - BUF_SIZE &&\n"
            "\t    !strcmp(cached_boot, boot_id))")
    replace(rmtfs, 'fprintf(f, "%lld %llx\\n", (long long)bt.tv_sec, (unsigned long long)buf_pa);',
            'fprintf(f, "%s %llx\\n", boot_id, (unsigned long long)buf_pa);')


def prepare_station_disconnect(radio, header):
    replace(radio, """void radio_disconnect(void)	/* test hook: drop the link as a deauth would */
{
	if (s_state == S_UP)
		w_link_lost("asked");
}""",
            """void radio_disconnect(void)
{
	/* A user leave also cancels an association queued behind a scan. */
	s_join_asked = 0;
	if (s_state != S_IDLE)
		w_link_lost("asked");
	else
		s_result = ENOTCONN;
}""")
    replace(header, "drop a joined link (tests the rejoin)",
            "cancel a pending association or drop a joined link")


def prepare(flame, output, identity_seed):
    if not identity_seed:
        raise ValueError("identity-seed must not be empty")
    actual = subprocess.check_output(["git", "-C", str(flame), "rev-parse", "HEAD"], text=True).strip()
    if actual != FLAME_SHA:
        raise ValueError(f"source pin mismatch: {actual}")
    shutil.copytree(flame / "phone/wifi", output,
                    ignore=shutil.ignore_patterns("out", "*.o"))
    digest = hashlib.sha256(("renoace-ios16/wifi0/" + identity_seed).encode()).digest()
    address = bytes([(digest[0] & 0xfc) | 2]) + digest[1:6]
    initializer = ", ".join(f"0x{byte:02x}" for byte in address)
    radio = output / "radio.c"
    prepare_station_disconnect(radio, output / "radio.h")
    replace(radio, "0x02, 0x50, 0x49, 0x58, 0x45, 0x4c", initializer)
    replace(radio,
            "#define POOL_PA\t\t0xE0000000ull\n#define POOL_SIZE\t0x01000000ull\nstatic uint64_t pool_next = POOL_PA;",
            "#define POOL_SIZE\t0x01000000ull\nstatic uint64_t pool_pa, pool_next;")
    replace(radio, "\tsize = (size + 0xfff) & ~0xfffull;\n\tif (pool_next + size > POOL_PA + POOL_SIZE)",
            "\tif (!size || size > POOL_SIZE) return 0;\n"
            "\tif (!pool_pa) {\n"
            "\t\t/* Contiguous allocation can fail once while VM reclaims pages. */\n"
            "\t\tfor (unsigned attempt = 0; attempt < 3 && !pool_pa; ++attempt)\n"
            "\t\t\tpool_pa = pm_alloc(POOL_SIZE, 0x4000);\n"
            "\t\tif (!pool_pa) return 0;\n"
            "\t\tif (pool_pa + POOL_SIZE > 0x100000000ull) {\n"
            "\t\t\tpm_free(pool_pa);\n\t\t\tpool_pa = 0;\n\t\t\treturn 0;\n\t\t}\n"
            "\t\tpool_next = pool_pa;\n"
            "\t\tLOG(\"PCLM10 WLAN: allocated DMA pool at %llx\", (unsigned long long)pool_pa);\n"
            "\t}\n\tsize = (size + 0xfff) & ~0xfffull;\n"
            "\tif (size > pool_pa + POOL_SIZE - pool_next)")
    replace(radio, "(unsigned long long)POOL_PA", "(unsigned long long)pool_pa")
    replace(radio,
            " *  - copy engines at 0x18800000 + 0x240000, polled (no interrupts); rings and buffers in RAM below\n"
            " *    4 GB that XNU does not manage (0xE0000000: /dev/pmem maps it as device memory, so no cache\n"
            " *    maintenance is needed; WMI host memory chunks only take 32-bit addresses).",
            " *  - copy engines at 0x18800000 + 0x240000, polled; DMA buffers are allocated by XNU below\n"
            " *    4 GB and accessed through /dev/pmem with cache maintenance. The Pixel's fixed pool would\n"
            " *    overlap PCLM10's XNU memory. WMI host memory chunks only take 32-bit addresses.\n"
            " *    shortcut: a failed daemon restart can retain its pool until reboot; reclaim after verified modem shutdown.")
    wlfw = output / "wlfw.c"
    replace(wlfw, "0x8bc00000ull", "0x9b000000ull")
    replace(wlfw, "bdwlan-flame.bin", "bdwlan-pclm10.bin")
    replace(wlfw, "bdwlan-flame-PROTO1.1.bin", "bdwlan-pclm10.bin")
    replace(wlfw, '#include "wlfw.h"', '#include "wlfw.h"\n#include "radio.h"')
    replace(wlfw, "\t\tstatic const uint8_t mac[6] = { 0x02, 0x50, 0x49, 0x58, 0x45, 0x4c };\n"
            "\t\tqmi_tlv(&q, 0x10, mac, 6);", "\t\tqmi_tlv(&q, 0x10, radio_mac, 6);")
    wland = output / "wland.c"
    replace(output / "pdmapper.c", "\t\tuint8_t list[512];", "\t\tuint8_t list[512] = {0};")
    # The phone's modemr.jsn also advertises this root-PD service.
    replace(output / "pdmapper.c",
            '\t{ "tms/servreg", "msm/modem/root_pd", 180 },',
            '\t{ "tms/pdr_enabled", "msm/modem/root_pd", 180 },\n'
            '\t{ "tms/servreg", "msm/modem/root_pd", 180 },')
    replace(wland, "#define MPSS_SIZE\t0x0b400000ull", "#define MPSS_SIZE\t0x0a000000ull")
    # shortcut: keep the shared rail at BT's DT voltage until a common vote owner exists.
    replace(wland, '{ "ldoc11", 3104 }', '{ "ldoc11", 3312 }')
    prepare_firmware_reader(wland)
    prepare_bringup_once(wland)
    prepare_network_test(wland)
    prepare_link_state(output / "bridge.c")
    prepare_network_config(output / "bridge.c")
    prepare_rmtfs_boot_identity(output / "rmtfs.c")
    replace(output / "build.sh",
            "../../work/userland/bin/ios-cc -O2",
            "xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=16.0 -O2 -fobjc-arc -fblocks "
            "-framework CoreFoundation -framework Foundation -framework SystemConfiguration "
            "-framework CoreGraphics -framework IOSurface "
            "pclm10-nettest.m pclm10-browser-probe.c pclm10-bootstrap-clock.c pclm10-safari-preferences.m pclm10-angle-probe.c")
    replace(output / "build.sh", "codesign -f -s - out/wland",
            "codesign -f -s - --entitlements pclm10-nettest-ents.plist out/wland")
    print("PCLM10 wland source prepared; requires this device's firmware and calibration before execution")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flame", required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--out", required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--identity-seed", required=True)
    args = parser.parse_args()
    prepare(args.flame, args.out, args.identity_seed)


if __name__ == "__main__":
    main()
