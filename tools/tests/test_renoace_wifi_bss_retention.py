"""Exercise prepared production BSS handlers; reverse only the tracked fix in temp."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "out/community-pclm10/xnu-gpu/bsd/dev/flame_wlan.c"
INPUTS = ROOT / "out/community-pclm10/kernel-linux-attempt50/inputs.json"
PATCH = ROOT / "device/renoace/wifi/upstream-0124-wlan-retention.patch"
CASES = ("initial", "scan-window", "other-bss", "refresh", "down", "different-link")
NEGATIVE_CASES = {"scan-window", "other-bss", "refresh"}

C_CASES = r'''
static struct fw_bss sample(void) {
    struct fw_bss b = {0};
    b.bssid[0] = 2; b.bssid[5] = 1;
    b.ssid[0] = 7; b.ssid_len = 1;
    b.frequency = 2412; b.rssi = -42; b.capability = 0x11;
    b.beacon_interval = 100; b.elements_len = 4;
    b.elements[0] = 48; b.elements[1] = 2; b.elements[2] = 1;
    return b;
}
static void send_event(unsigned type, const void *data, size_t size) {
    assert(accept_event(type, data, size) == 0);
}
static void expect_metadata(const struct fw_bss *b) {
    struct flame_wlan_bss got;
    assert(flame_wlan_link_bss(&got));
    assert(!memcmp(got.bssid, b->bssid, 6));
    assert(got.ssid_length == b->ssid_len && !memcmp(got.ssid, b->ssid, b->ssid_len));
    assert(got.frequency == b->frequency && got.rssi == b->rssi);
    assert(got.capability == b->capability && got.beacon_interval == b->beacon_interval);
    assert(got.elements_length == b->elements_len);
    assert(memcmp(got.elements, b->elements, b->elements_len) == 0);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    struct fw_bss b = sample();
    struct fw_link link = {0};
    link.up = 1; link.ssid[0] = b.ssid[0]; link.ssid_len = 1;
    memcpy(link.bssid, b.bssid, 6);
    send_event(FW_BSS, &b, sizeof b);
    send_event(FW_LINK, &link, sizeof link);
    expect_metadata(&b);
    if (!strcmp(argv[1], "initial")) return 0;
    if (!strcmp(argv[1], "refresh")) {
        b.rssi = -30; b.elements[3] = 9;
        send_event(FW_BSS, &b, sizeof b);
    }
    if (!strcmp(argv[1], "scan-window") || !strcmp(argv[1], "refresh") ||
        !strcmp(argv[1], "other-bss")) {
        send_event(FW_BSS_BEGIN, NULL, 0);
        if (!strcmp(argv[1], "other-bss")) {
            struct fw_bss other = sample(); other.bssid[5] = 9;
            send_event(FW_BSS, &other, sizeof other);
        }
        expect_metadata(&b);
        return 0;
    }
    if (!strcmp(argv[1], "down")) {
        link.up = 0; send_event(FW_LINK, &link, sizeof link);
        struct flame_wlan_bss got; assert(!flame_wlan_link_bss(&got));
        return 0;
    }
    assert(!strcmp(argv[1], "different-link"));
    link.bssid[5] = 8; link.ssid[0] = 9;
    send_event(FW_LINK, &link, sizeof link);
    struct flame_wlan_bss got; assert(flame_wlan_link_bss(&got));
    assert(!memcmp(got.bssid, link.bssid, 6) && got.ssid[0] == 9);
    assert(got.frequency == 0 && got.rssi == 0);
    assert(got.capability == 0 && got.elements_length == 0);
    return 0;
}
'''


@unittest.skipUnless(shutil.which("cc") and shutil.which("git"), "requires native cc and git")
class WifiBssRetentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not SOURCE.is_file() or not INPUTS.is_file():
            raise unittest.SkipTest("requires prepared source and kernel50 inputs manifest")
        cls.original = SOURCE.read_bytes()
        expected = json.loads(INPUTS.read_text())["drivers"]["bsd/dev/flame_wlan.c"]
        if hashlib.sha256(cls.original).hexdigest() != expected:
            raise AssertionError("prepared production source differs from kernel50 inputs")
        cls.production = cls.original.decode().replace("\r\n", "\n")

    def setUp(self):
        self.addCleanup(self.assert_production_unchanged)

    def assert_production_unchanged(self):
        self.assertEqual(SOURCE.read_bytes(), self.original, "test modified production source")

    def compile_handler(self, directory, source, label):
        structure = source[source.index("struct flame_wlan_bss {"):
                           source.index("void (*flame_wlan_ready_hook)")]
        globals_ = source[source.index("static struct fw_link fw_link;"):
                          source.index("static int32_t fw_scan_status")]
        start = source.index("bool\nflame_wlan_link_bss(")
        lookup = source[start:source.index("\n}", start) + 2]
        bss_cases = source[source.index("\tcase FW_BSS_BEGIN:"):
                           source.index("\tcase FW_SCAN_DONE:")]
        link_case = source[source.index("\tcase FW_LINK: {"):source.index("\tcase FW_RX:")]
        header = (SOURCE.parents[1] / "sys/flame_wlan.h").read_text()
        fixture = r'''
#define _DEFAULT_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#include <errno.h>
''' + header + structure + r'''
static bool fw_link_up;
static int fw_lock;
static void lck_mtx_lock(int *lock) { assert(lock == &fw_lock); }
static void lck_mtx_unlock(int *lock) { assert(lock == &fw_lock); }
static void (*flame_wlan_link_hook)(bool up);
''' + globals_ + lookup + r'''
static int accept_event(unsigned type, const void *payload, size_t size) {
    struct fw_hdr h = {.len = (uint16_t)size};
    const uint8_t *p = payload;
    switch(type) {
''' + bss_cases + link_case + r'''
    default: return EINVAL;
    }
    return 0;
}
''' + C_CASES
        path = Path(directory)
        c = path / (label + ".c")
        c.write_text(fixture)
        binary = path / label
        subprocess.run(["cc", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
                        str(c), "-o", str(binary)], check=True, capture_output=True, text=True)
        return binary

    def test_actual_prepared50_bss_handlers(self):
        with tempfile.TemporaryDirectory(prefix="renoace-bss-production-") as directory:
            binary = self.compile_handler(directory, self.production, "production")
            for case in CASES:
                with self.subTest(case=case):
                    run = subprocess.run([str(binary), case], capture_output=True, text=True, timeout=5)
                    self.assertEqual(run.returncode, 0, run.stderr)

    def test_reversing_only_retention_patch_reproduces_three_failures(self):
        with tempfile.TemporaryDirectory(prefix="renoace-bss-reversed-") as directory:
            path = Path(directory)
            isolated = path / "bsd/dev/flame_wlan.c"
            isolated.parent.mkdir(parents=True)
            isolated.write_text(self.production)
            subprocess.run(["git", "init", "-q", directory], check=True, capture_output=True)
            subprocess.run(["git", "-C", directory, "apply", "--reverse", str(PATCH)],
                           check=True, capture_output=True, text=True)
            reversed_source = isolated.read_text()
            self.assertNotEqual(reversed_source, self.production)
            # Forward application must restore exactly the normalized production input.
            subprocess.run(["git", "-C", directory, "apply", str(PATCH)],
                           check=True, capture_output=True, text=True)
            self.assertEqual(isolated.read_text(), self.production)
            binary = self.compile_handler(directory, reversed_source, "retention-reversed")
            for case in CASES:
                with self.subTest(case=case):
                    run = subprocess.run([str(binary), case], capture_output=True, text=True, timeout=5)
                    if case in NEGATIVE_CASES:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertIn("Assertion", run.stderr)
                        self.assertIn("got.frequency == b->frequency", run.stderr)
                        self.assertNotIn("AddressSanitizer", run.stderr)
                        self.assertNotIn("runtime error:", run.stderr)
                    else:
                        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
