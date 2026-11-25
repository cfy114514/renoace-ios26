"""Run the actual GPIO bus code against a small open-drain wire model."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HEADER = ROOT / "device/renoace/battery/pclm10_battery_gpio.h"
MODEL = r'''
#include <cassert>
#include <cstdint>
#include <vector>
#include <string>
using vm_offset_t = uintptr_t;
static vm_offset_t bq_gpio;
static unsigned cfg[2], latch[2], writes, starts, stops, clocks, bits, byte;
static unsigned fail_clock, collision_clock, nack_clock, map_calls;
static bool started, slave_done, busy, map_fail;
static std::vector<unsigned> tx;
static const unsigned initial_cfg[2] = {0x164u, 0x124u};
static const uint8_t data_bytes[] = {0x34, 0x12, 0x78, 0x56};
static bool driving(unsigned pin) {
    return !(cfg[pin] & 0x3cu) && (cfg[pin] & 0x200u) && !(latch[pin] & 2u);
}
static bool scl(void) {
    return !busy && !driving(1) &&
        !(started && fail_clock && clocks + 1 == fail_clock);
}
static bool slave_low(void) {
    if (!started || !scl()) return false;
    if (collision_clock && clocks == collision_clock) return true;
    if (starts < 2 || clocks <= 9)
        return clocks && clocks % 9 == 0 && clocks != nack_clock;
    if (slave_done) return false;
    unsigned n = clocks - 10, bit = n % 9;
    return bit < 8 && !(data_bytes[(n / 9) % 4] & (1u << (7 - bit)));
}
static bool sda(void) { return !driving(0) && !slave_low(); }
static vm_offset_t ml_io_map(unsigned p, unsigned n) {
    assert(p == 0x03500000u && n == 0x30000u);
    ++map_calls; return map_fail ? 0 : 1;
}
static void IODelay(unsigned) {}
static unsigned bq_rd(unsigned off) {
    unsigned pin = off / 0x1000u;
    assert(pin == 27 || pin == 28); pin -= 27;
    if (!(off & 4u)) return cfg[pin];
    return latch[pin] | ((pin ? scl() : sda()) ? 1u : 0u);
}
static void bq_wr(unsigned off, unsigned value) {
    unsigned pin = off / 0x1000u;
    assert(pin == 27 || pin == 28); pin -= 27;
    bool old_clock = scl(), old_data = sda();
    ++writes;
    if (off & 4u) latch[pin] = value & 2u; else cfg[pin] = value;
    bool new_clock = scl(), new_data = sda();
    if (!pin && old_clock && new_clock && old_data && !new_data) {
        started = true; slave_done = false; ++starts; clocks = bits = byte = 0;
    } else if (!pin && old_clock && new_clock && !old_data && new_data) {
        ++stops; started = false;
    }
    if (!old_clock && new_clock && started) {
        ++clocks;
        if ((starts < 2 || clocks <= 8) && clocks % 9) {
            byte = (byte << 1) | (driving(0) ? 0u : 1u);
            if (++bits == 8) { tx.push_back(byte); bits = byte = 0; }
        }
        if (starts >= 2 && clocks > 9 && clocks % 9 == 0 && !driving(0))
            slave_done = true;
    }
}
#include "pclm10_battery_gpio.h"
static void reset(void) {
    cfg[0] = initial_cfg[0]; cfg[1] = initial_cfg[1];
    latch[0] = 2; latch[1] = 0;
    bq_gpio = writes = starts = stops = clocks = bits = byte = 0;
    fail_clock = collision_clock = nack_clock = map_calls = 0;
    started = slave_done = busy = map_fail = false; tx.clear();
}
static void restored(void) {
    assert(cfg[0] == initial_cfg[0] && cfg[1] == initial_cfg[1]);
    assert(latch[0] == 2 && latch[1] == 0);
}
int main(void) {
    reset(); uint16_t word = 0xbeef;
    assert(bq_read_word(0x2c, &word) && word == 0x1234);
    assert(starts == 2 && stops == 1);
    assert((tx == std::vector<unsigned>{0xaa, 0x2c, 0xab})); restored();
    reset(); uint8_t block[4] = {};
    assert(bq_read_block(0x40, block, 4));
    for (unsigned i = 0; i < 4; ++i) assert(block[i] == data_bytes[i]);
    assert(starts == 2 && stops == 1); restored();
    reset(); assert(bq_write_word(0, 1));
    assert((tx == std::vector<unsigned>{0xaa, 0, 1, 0}));
    assert(stops == 1); restored();
    reset(); assert(bq_write_word(0x3e, 0x71));
    assert((tx == std::vector<unsigned>{0xaa, 0x3e, 0x71, 0})); restored();
    reset(); assert(!bq_write_word(0, 0x8000)); assert(writes == 0 && map_calls == 0);
    reset(); assert(!bq_read_block(0x40, block, 5)); assert(writes == 0);
    reset(); assert(!bq_read_word(0, nullptr)); assert(writes == 0);
    reset(); busy = true; word = 0xbeef;
    assert(!bq_read_word(8, &word)); assert(writes == 0 && word == 0xbeef); restored();
    reset(); map_fail = true;
    assert(!bq_read_word(8, &word)); assert(writes == 0); restored();
    reset(); nack_clock = 9;
    assert(!bq_read_word(8, &word)); assert(stops == 1 && word == 0xbeef); restored();
    reset(); collision_clock = 1;
    assert(!bq_read_word(8, &word)); assert(stops == 0 && word == 0xbeef); restored();
    reset(); fail_clock = 1;
    assert(!bq_read_word(8, &word)); assert(stops == 0 && word == 0xbeef); restored();
    reset(); fail_clock = 28;
    assert(!bq_read_word(8, &word)); assert(word == 0xbeef); restored();
}
'''


@unittest.skipUnless(sys.platform == "linux" and shutil.which("c++"),
                     "requires a native Linux C++ compiler and sanitizers")
class BatteryGpioTests(unittest.TestCase):
    def test_production_bus_transactions_and_cleanup(self):
        with tempfile.TemporaryDirectory(prefix="renoace-gpio-") as directory:
            cpp = Path(directory) / "bus.cpp"
            cpp.write_text(MODEL)
            binary = Path(directory) / "bus"
            result = subprocess.run(
                ["c++", "-std=c++11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                 "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
                 "-I", str(HEADER.parent), str(cpp), "-o", str(binary)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
