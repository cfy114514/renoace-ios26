import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_wifi import prepare


@unittest.skipUnless((ROOT / "references/ios-flame/phone/wifi").is_dir(), "pinned flame source is not installed")
class RenoAceWifiTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / "out/community-pclm10"
        parent.mkdir(parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name) / "wifi"
        prepare(ROOT / "references/ios-flame", self.output, "fixture-wifi")

    def test_same_identity_in_adt_and_wireless_protocols(self):
        sys.path.insert(0, str(ROOT / "references/ios-sweet/tools"))
        spec = importlib.util.spec_from_file_location(
            "pclm10_wifi_adt", ROOT / "references/community-pclm10/scripts/mkadt-sweet-pclm10.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        tree = builder.build(d22ap_adt=None, identity_seed="fixture-wifi")
        chosen = next(node for node in tree.children if node.name == "chosen")
        radio = (self.output / "radio.c").read_text()
        self.assertNotIn("POOL_PA", radio)
        match = re.search(r"const uint8_t radio_mac\[6\] = \{([^}]+)\}", radio)
        address = bytes(int(byte.strip(), 0) for byte in match[1].split(","))
        self.assertEqual(address, chosen.prop("mac-address-wifi0"))
        wlfw = (self.output / "wlfw.c").read_text()
        self.assertIn("qmi_tlv(&q, 0x10, radio_mac, 6)", wlfw)
        self.assertNotIn("bdwlan-flame", wlfw)
        self.assertIn('{ "ldoc11", 3312 }', (self.output / "wland.c").read_text())
        with self.assertRaises(FileExistsError):
            prepare(ROOT / "references/ios-flame", self.output, "fixture-wifi")
        with self.assertRaises(ValueError):
            prepare(ROOT / "references/ios-flame", self.output.parent / "empty", "")

    @unittest.skipUnless(shutil.which("cc"), "C allocator test requires a host C compiler")
    def test_dma_pool_rejects_high_addresses_and_exhaustion(self):
        radio = (self.output / "radio.c").read_text()
        start = radio.index("static uint64_t pool_alloc(uint64_t size)")
        end = radio.index("\n}", start) + 2
        source = r'''
#include <assert.h>
#include <stdint.h>
#define POOL_SIZE 0x01000000ull
#define LOG(...) ((void)0)
static uint64_t pool_pa, pool_next, supplied;
static unsigned allocs, frees, zeroes;
static uint64_t pm_alloc(uint64_t size, uint64_t align) {
    assert(size == POOL_SIZE && align == 0x4000); allocs++; return supplied;
}
static void pm_free(uint64_t pa) { assert(pa == supplied); frees++; }
static void pool_zero(uint64_t pa, uint64_t size) {
    assert(pa >= pool_pa && size && pa + size <= pool_pa + POOL_SIZE); zeroes++;
}
''' + radio[start:end] + r'''
int main(void) {
    assert(!pool_alloc(0) && !pool_alloc(UINT64_MAX) && !allocs);
    supplied = 0xc1000000;
    assert(pool_alloc(1) == supplied);
    assert(pool_alloc(POOL_SIZE - 0x1000) == supplied + 0x1000);
    assert(!pool_alloc(1) && allocs == 1 && zeroes == 2);
    pool_pa = pool_next = 0; supplied = 0x100000000ull;
    assert(!pool_alloc(4) && frees == 1 && !pool_pa);
    supplied = 0;
    assert(!pool_alloc(4) && frees == 1 && zeroes == 2);
    return 0;
}
'''
        test = self.output.parent / "pool.c"
        executable = self.output.parent / "pool-test"
        test.write_text(source, encoding="utf-8")
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(test), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)


if __name__ == "__main__":
    unittest.main()
