from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_wifi import prepare_link_state, prepare_network_test


@unittest.skipUnless(shutil.which("cc"), "requires a native C compiler")
class WifiStateTests(unittest.TestCase):
    def compile_and_run(self, directory, source, cases=("",)):
        path = Path(directory)
        (path / "state.c").write_text(source)
        executable = path / "state"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined",
                        "-I", str(ROOT / "references/ios-flame/phone/wifi"),
                        str(path / "state.c"), "-o", str(executable)], check=True)
        return [subprocess.run([str(executable), case], cwd=path, check=True, capture_output=True, text=True)
                for case in cases]

    def test_link_event_has_measured_bss_without_finishing_pending_scan(self):
        with tempfile.TemporaryDirectory(prefix="renoace-wifi-state-") as directory:
            path = Path(directory)
            bridge = path / "bridge.c"
            shutil.copyfile(ROOT / "references/ios-flame/phone/wifi/bridge.c", bridge)
            prepare_link_state(bridge)
            text = bridge.read_text()
            send = text[text.index("static void bridge_send"):text.index("static void bridge_rx")]
            link = text[text.index("static unsigned bridge_publish_bss(void);"):
                        text.index("\nint bridge_open")]
            # Execute the pinned kernel's BSS/link cases and lookup, not a reimplementation.
            subprocess.run(["git", "init", "-q", directory], check=True)
            for number in ("0123", "0124"):
                patch, = (ROOT / "references/ios-flame/xnu/patches").glob(number + "-*.patch")
                subprocess.run(["git", "-C", directory, "apply", "--whitespace=nowarn",
                                "--include=bsd/dev/flame_wlan.c", str(patch)], check=True)
            kernel = (path / "bsd/dev/flame_wlan.c").read_text()
            bss = kernel[kernel.index("struct flame_wlan_bss {"):
                         kernel.index("\nvoid (*flame_wlan_ready_hook)")]
            lookup = kernel[kernel.index("bool\nflame_wlan_link_bss("):
                            kernel.index("\nbool\nflame_wlan_transmit")]
            cases = kernel[kernel.index("\tcase FW_BSS_BEGIN:"):kernel.index("\tcase FW_RX:")]
            source = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "radio.h"
#include "flamewlan.h"
''' + bss + r'''
static int fw_lock, scan_done, link_events, sent, no_match;
static int32_t fw_scan_status, fw_join_status, fw_left_status;
static bool fw_link_up, fw_link_bss_heard;
static struct fw_link fw_link;
static struct flame_wlan_bss fw_link_bss;
#define FW_BSS_MAX 64
static struct flame_wlan_bss fw_bss[FW_BSS_MAX];
static unsigned fw_nbss;
static void lck_mtx_lock(int *lock) { assert(lock == &fw_lock); }
static void lck_mtx_unlock(int *lock) { assert(lock == &fw_lock); }
static void fw_wake_status(int32_t *status, const uint8_t *p, size_t length) {
    assert(length == sizeof(*status)); memcpy(status, p, length);
    if (status == &fw_scan_status) scan_done++;
}
#define bzero(p, n) memset(p, 0, n)
''' + lookup + r'''
static void observe_link(bool up) {
    struct flame_wlan_bss current;
    link_events++;
    assert(flame_wlan_link_bss(&current) == up);
    if (up) {
        assert(current.rssi == -45 && current.frequency == 2457);
        assert(current.bssid[5] == 2); /* The first BSS has the same SSID, weaker RSSI. */
        assert(current.beacon_interval == 100 && current.elements_length == 3);
    }
}
static void (*flame_wlan_link_hook)(bool) = observe_link;
static int kernel_message(struct fw_hdr h, const uint8_t *p) {
    switch (h.type) {
''' + cases + r'''
    default: assert(0);
    }
    return 0;
}
static ssize_t capture_write(int fd, const void *bytes, size_t length) {
    assert(fd == 7 && length >= sizeof(struct fw_hdr));
    struct fw_hdr h; memcpy(&h, bytes, sizeof(h)); assert(length == sizeof(h) + h.len);
    sent++;
    assert(kernel_message(h, (const uint8_t *)bytes + sizeof(h)) == 0);
    return (ssize_t)length;
}
static int bfd = 7;
static uint64_t link_ms(void) { return 29000; }
unsigned radio_ssid(uint8_t ssid[32], uint8_t bssid[6]) {
    memcpy(ssid, "fixture", 7); memset(bssid, 0, 6); bssid[5] = 2; return 7;
}
int radio_heard(unsigned i, struct radio_bss *out) {
    if (i == 3) return -1;
    memset(out, 0, sizeof(*out));
    memcpy(out->ssid, "fixture", 7); out->ssid_len = 7;
    out->bssid[5] = (uint8_t)(i + 1);
    out->rssi = i == 1 ? -45 : -80; out->freq = i == 1 ? 2457 : 5240;
    out->bintval = 100; out->capab = 0x11; out->ie_len = 3;
    memcpy(out->ie, "\1\1\2", 3);
    out->age_ms = i == 2 || no_match ? 120001 : 1000;
    return 0;
}
#define write capture_write
''' + send + link + r'''
int main(void) {
    bridge_link(1);
    assert(sent == 4 && link_events == 1 && scan_done == 0 && fw_nbss == 2);
    /* Repeated up keeps the sample and must not synthesize a second link event. */
    bridge_link(1);
    assert(link_events == 1 && scan_done == 0);
    bridge_list(0);
    assert(scan_done == 1 && fw_scan_status == 0);
    struct flame_wlan_bss current;
    assert(flame_wlan_link_bss(&current) && current.rssi == -45);
    int previous = sent;
    bridge_link(0);
    assert(sent == previous + 1 && link_events == 2 && !flame_wlan_link_bss(&current));
    /* No measurement must remain unknown; never invent a strong signal. */
    no_match = 1; flame_wlan_link_hook = NULL;
    bridge_link(1);
    assert(flame_wlan_link_bss(&current) && current.rssi == 0 && current.frequency == 0);
    assert(scan_done == 1 && fw_nbss == 0);
    return 0;
}
'''
            before = source.replace("\tif (up)\n\t\tbridge_publish_bss();\n", "")
            with self.assertRaises(subprocess.CalledProcessError) as rejected:
                self.compile_and_run(directory, before)
            self.assertIn("current.rssi == -45", rejected.exception.stderr)
            self.compile_and_run(directory, source)

    def test_signal_query_is_read_only_and_reports_errors_without_zero_samples(self):
        text = (ROOT / "device/renoace/wifi/nettest.m").read_text()
        diagnostic = text[text.index("/* Read-only ABI from pinned flame"):
                          text.index("\n@interface LSApplicationWorkspace")]
        source = r'''
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
static int scenario, calls, closes;
static int fake_socket(int domain, int kind, int protocol) {
    assert(domain == AF_INET && kind == SOCK_DGRAM && protocol == 0);
    if (scenario == 1) { errno = EMFILE; return -1; }
    return 7;
}
static int fake_ioctl(int fd, unsigned long request, void *data);
static int fake_close(int fd) { assert(fd == 7); closes++; return 0; }
#define socket fake_socket
#define ioctl fake_ioctl
#define close fake_close
''' + diagnostic + r'''
static int fake_ioctl(int fd, unsigned long request, void *data) {
    struct pclm10_apple80211_req *q = data;
    const int types[] = {13, 16, 103};
    assert(fd == 7 && request == 0xc02869c9UL && calls < 3);
    assert(!strcmp(q->interface, "en0") && q->type == types[calls++]);
    if (scenario == 2 || (scenario == 3 && q->type == 16)) { errno = ENXIO; return -1; }
    if (q->type == 13) {
        assert(!q->length && !q->data); q->value = 4;
    } else if (q->type == 16) {
        assert(q->length == 52 && q->data);
        struct pclm10_apple80211_rssi *r = (void *)(uintptr_t)q->data;
        r->version = r->radios = 1; r->unit = 0; r->all = r->all_ext = -45;
    } else {
        assert(q->length == 24 && q->data); /* No SSID, BSSID, IEs or key query. */
        struct pclm10_apple80211_network *n = (void *)(uintptr_t)q->data;
        n->version = 1; n->channel = 10; n->rssi = -45;
    }
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2); scenario = atoi(argv[1]);
    assert(pclm10_wifi_signal_status() == (scenario != 0));
    assert(calls == (scenario == 1 ? 0 : 3) && closes == (scenario != 1));
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix="renoace-wifi-query-") as directory:
            good, socket_error, ioctl_error, partial = self.compile_and_run(
                directory, source, ("0", "1", "2", "3"))
        self.assertIn("unit=0 all=-45 all_ext=-45", good.stdout)
        self.assertIn("channel=10", good.stdout)
        self.assertIn("socket errno=", socket_error.stdout)
        self.assertNotIn("RSSI version=", ioctl_error.stdout)
        self.assertNotIn("CURRENT_NETWORK version=", ioctl_error.stdout)
        self.assertNotIn("RSSI version=", partial.stdout)
        self.assertIn("CURRENT_NETWORK version=", partial.stdout)


class WifiStatusCommandTests(unittest.TestCase):
    def test_status_dispatch_precedes_hardware_and_has_no_browser_clock_side_effect(self):
        with tempfile.TemporaryDirectory(prefix="renoace-wifi-command-") as directory:
            wland = Path(directory) / "wland.c"
            shutil.copyfile(ROOT / "references/ios-flame/phone/wifi/wland.c", wland)
            prepare_network_test(wland)
            text = wland.read_text()
            self.assertLess(text.index('!strcmp(argv[1], "net-status")'), text.index("\tpm_init();"))
            source = wland.with_name("pclm10-nettest.m").read_text()
            entry = source.split("pclm10_wifi_netstatus(void)\n{", 1)[1].split("\n}", 1)[0]
            self.assertIn("alarm(10);", entry)
            self.assertIn("pclm10_wifi_signal_status();", entry)
            self.assertIn("pclm10_wifi_store_status();", entry)
            for effect in ("bootstrap_clock", "safari", "posix_spawn", "upstream_nettest"):
                self.assertNotIn(effect, entry)


if __name__ == "__main__":
    unittest.main()
