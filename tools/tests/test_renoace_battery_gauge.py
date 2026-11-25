"""Run the actual gauge header on a native Linux compiler with fully mocked I/O."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HEADER = ROOT / "device/renoace/battery/pclm10_battery_gauge.h"
VENDOR = ROOT / "out/community-pclm10/battery-vendor-source"
COMPILER = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")

MOCK_AND_CASES = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

struct Operation {
    char kind;
    unsigned reg, value;
    bool ok;
    unsigned partial;
};
static std::vector<Operation> operations;
static unsigned cursor, scenarios;

static Operation next(char kind, unsigned reg) {
    assert(cursor < operations.size());
    Operation op = operations[cursor++];
    assert(op.kind == kind && op.reg == reg);
    return op;
}
static bool bq_write_word(uint8_t reg, uint16_t value) {
    // Assert the complete write allowlist independently of the expectation queue.
    assert((reg == 0x00 && value == 0x0001) ||
           (reg == 0x3e && value == 0x0071));
    Operation op = next('w', reg);
    assert(op.value == value);
    return op.ok;
}
static bool bq_read_word(uint8_t reg, uint16_t *out) {
    Operation op = next('r', reg);
    *out = static_cast<uint16_t>(op.value); // Failed reads may still touch output.
    return op.ok;
}
static bool bq_read_block(uint8_t reg, uint8_t *out, unsigned count) {
    Operation op = next('b', reg);
    assert(count == 4 && op.partial <= count);
    for (unsigned i = 0; i < op.partial; ++i)
        out[i] = static_cast<uint8_t>(op.value >> (8 * i));
    return op.ok;
}
static void IODelay(unsigned usec) {
    next('d', usec);
}

#include "pclm10_battery_gauge.h"
#include "pclm10_battery_gauge.h" // Exercise the include guard.

static void add(char kind, unsigned reg, unsigned value = 0,
                bool ok = true, unsigned partial = 4) {
    operations.push_back({kind, reg, value, ok, partial});
}
static void reset() {
    operations.clear();
    cursor = 0;
}
static void identify(unsigned id) {
    add('w', 0x00, 0x0001);
    add('d', 66);
    add('r', 0x00, id);
    add('d', 66);
}
static void optional(unsigned id, unsigned temp = 2981, unsigned current = 120,
                     bool temp_ok = true, bool current_ok = true) {
    add('r', id == 0x0421 ? 0x02 : 0x06, temp, temp_ok);
    add('r', id == 0x0421 ? 0x10 : (id == 0xffa5 ? 0x0c : 0x14),
        current, current_ok);
}
static void required(unsigned id, unsigned soc = 37, unsigned mv = 3800) {
    identify(id);
    add('r', id == 0x0421 ? 0x1c : 0x2c, soc);
    add('r', id == 0x0421 ? 0x04 : 0x08, mv);
}
static void dual(unsigned first, unsigned second) {
    identify(0xffa5);
    add('r', 0x2c, 37);
    add('w', 0x3e, 0x0071);
    add('d', 1000);
    add('b', 0x40, first | (second << 16));
}
static pclm10_bq_sample dirty() {
    return {0xffff, 0xffff, 0xffff, 0xffff, -123, -456, true, true};
}
static void check_zero(const pclm10_bq_sample &s) {
    assert(s.device_type == 0 && s.soc_percent == 0);
    assert(s.max_cell_mv == 0 && s.min_cell_mv == 0);
    assert(s.temperature_centi_c == 0 && s.raw_current_ma == 0);
    assert(!s.temperature_read_valid && !s.current_read_valid);
}
static pclm10_bq_sample run(bool expected, bool dual_cell = false) {
    pclm10_bq_sample s = dirty();
    assert(bq_read_sample(&s, dual_cell) == expected);
    assert(cursor == operations.size());
    if (!expected) check_zero(s);
    ++scenarios;
    return s;
}

int main() {
    reset();
    assert(!bq_read_sample(nullptr, false) && cursor == 0);
    ++scenarios;

    // Exact operation queues reject wrong table reads, especially FFA5 at 0x14.
    for (unsigned id : {0x0541u, 0x0421u, 0x0602u, 0xffa5u}) {
        reset(); required(id); optional(id);
        pclm10_bq_sample s = run(true);
        assert(s.device_type == id && s.soc_percent == 37);
        assert(s.max_cell_mv == 3800 && s.min_cell_mv == 3800);
        assert(s.temperature_read_valid && s.temperature_centi_c == 2500);
        assert(s.current_read_valid && s.raw_current_ma == 120);
    }
    for (unsigned id : {0u, 0xffffu, 0x1234u}) {
        reset(); identify(id); run(false);
    }
    // Failure at every required operation; later operations must not run.
    for (unsigned step : {0u, 2u, 4u, 5u}) {
        reset(); required(0x0541);
        operations[step].ok = false;
        operations.resize(step + 1);
        run(false);
    }
    for (unsigned soc : {0u, 100u, 101u, 65535u}) {
        reset(); identify(0x0541); add('r', 0x2c, soc);
        if (soc <= 100) {
            add('r', 0x08, 3800); optional(0x0541);
        }
        pclm10_bq_sample s = run(soc <= 100);
        if (soc <= 100) assert(s.soc_percent == soc);
    }
    for (unsigned mv : {0u, 2499u, 2500u, 5500u, 5501u, 7800u, 65535u}) {
        bool valid = mv >= 2500 && mv <= 5500;
        reset(); required(0x0541, 37, mv);
        if (valid) optional(0x0541);
        pclm10_bq_sample s = run(valid);
        if (valid) assert(s.min_cell_mv == mv && s.max_cell_mv == mv);
    }
    for (bool swap : {false, true}) {
        reset(); dual(swap ? 4301 : 3503, swap ? 3503 : 4301); optional(0xffa5);
        pclm10_bq_sample s = run(true, true);
        assert(s.max_cell_mv == 4301 && s.min_cell_mv == 3503);
        assert(s.max_cell_mv != (4301 + 3503) / 2);
    }
    reset(); dual(2500, 5500); optional(0xffa5); run(true, true);
    reset(); dual(3800, 3800); optional(0xffa5);
    pclm10_bq_sample equal = run(true, true);
    assert(equal.min_cell_mv == 3800 && equal.max_cell_mv == 3800);
    for (unsigned bad : {0u, 2499u, 5501u, 65535u}) {
        reset(); dual(bad, 3800); run(false, true);
        reset(); dual(3800, bad); run(false, true);
    }
    reset(); dual(3800, 4100);
    operations[5].ok = false; operations.resize(6); run(false, true);
    // A short failed block read, including a plausible first cell, must fail.
    for (unsigned partial : {0u, 1u, 2u, 3u, 4u}) {
        reset(); dual(3800, 4100);
        operations.back().ok = false; operations.back().partial = partial;
        run(false, true);
    }
    // Failure after an earlier successful sample must not retain any values.
    reset(); required(0x0541); optional(0x0541);
    pclm10_bq_sample reused = run(true);
    reset(); add('w', 0x00, 1, false);
    assert(!bq_read_sample(&reused, false)); check_zero(reused);
    assert(cursor == operations.size()); ++scenarios;

    for (unsigned valid_bits = 0; valid_bits < 4; ++valid_bits) {
        reset(); required(0xffa5);
        optional(0xffa5, 2981, 0xff88, valid_bits & 1, valid_bits & 2);
        pclm10_bq_sample s = run(true);
        assert(s.temperature_read_valid == bool(valid_bits & 1));
        assert(s.current_read_valid == bool(valid_bits & 2));
        assert(s.temperature_centi_c == ((valid_bits & 1) ? 2500 : 0));
        assert(s.raw_current_ma == ((valid_bits & 2) ? -120 : 0));
    }
    const unsigned currents[] = {0, 120, 0x7fff, 0x8000, 0xff88, 0xffff};
    const int expected_current[] = {0, 120, 32767, -32768, -120, -1};
    for (unsigned i = 0; i < 6; ++i) {
        reset(); required(0x0541); optional(0x0541, 2981, currents[i]);
        pclm10_bq_sample s = run(true);
        assert(s.current_read_valid && s.raw_current_ma == expected_current[i]);
    }
    // No undocumented sentinel rules: valid flags describe transport success.
    const unsigned temperatures[] = {0, 2331, 2730, 2731, 2981, 65535};
    const int expected_temp[] = {-27310, -4000, -10, 0, 2500, 628040};
    for (unsigned i = 0; i < 6; ++i) {
        reset(); required(0x0541); optional(0x0541, temperatures[i], 0);
        pclm10_bq_sample s = run(true);
        assert(s.temperature_read_valid && s.temperature_centi_c == expected_temp[i]);
    }
    std::printf("%u actual-header mock scenarios passed\n", scenarios);
}
'''


@unittest.skipUnless(sys.platform == "linux" and COMPILER,
                     "requires a native Linux C++ compiler and ASan/UBSan")
class BatteryGaugeTests(unittest.TestCase):
    def test_actual_header_with_sanitizers(self):
        sources = json.loads((VENDOR / "sources.json").read_text())
        self.assertEqual({Path(entry["source_path"]).name for entry in sources},
                         {"oppo_bq27541.c", "oppo_bq27541.h", "smb5-reg.h",
                          "oppo_charger.c"})
        self.assertEqual(len(sources), 4)
        for entry in sources:
            data = (VENDOR / Path(entry["source_path"]).name).read_bytes()
            self.assertEqual(len(data), entry["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
            blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
            self.assertEqual(hashlib.sha1(blob).hexdigest(), entry["git_blob_sha1"])

        before = HEADER.read_bytes()
        with tempfile.TemporaryDirectory(prefix="renoace-battery-gauge-") as directory:
            tree = Path(directory)
            cpp, binary = tree / "gauge.cpp", tree / "gauge"
            cpp.write_text(MOCK_AND_CASES)
            command = [COMPILER, "-std=c++11", "-O1", "-g",
                       "-Wall", "-Wextra", "-Werror", "-pedantic",
                       "-fno-pie", "-no-pie", "-fno-omit-frame-pointer",
                       "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                       "-I", str(HEADER.parent), str(cpp), "-o", str(binary)]
            build = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:halt_on_error=1",
                       UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
            result = subprocess.run([str(binary)], capture_output=True, text=True,
                                    env=env, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("actual-header mock scenarios passed", result.stdout)
            self.assertEqual(result.stderr, "")
            print(result.stdout.strip(), flush=True)
        self.assertEqual(HEADER.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
