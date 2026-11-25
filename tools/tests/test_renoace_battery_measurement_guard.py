"""Execute the canonical production poll method with synthetic PMIC/gauge reads."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_gpu import apply_battery

MOCK = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#define IOLog(...) ((void)0)
__SAMPLE_STRUCT__
static uint8_t usb, path, charger, err, thermal, apsd, result;
static int bad_reg;
static bool gauge_ok;
static unsigned gauge_calls;
static pclm10_bq_sample seed;
static void reset(void) {
    usb = 0; path = 0x11; charger = 2; err = thermal = 0;
    apsd = 0x11; result = 1; bad_reg = -1; gauge_calls = 0; gauge_ok = true;
    seed = {}; seed.device_type = 0xffa5; seed.soc_percent = 37;
    seed.max_cell_mv = 4100; seed.min_cell_mv = 4000;
    seed.temperature_centi_c = 2500; seed.raw_current_ma = 120;
    seed.temperature_read_valid = seed.current_read_valid = true;
}
static int sweet_spmi_read(unsigned sid, unsigned reg, uint8_t *out) {
    assert(sid == 2);
    if ((int)reg == bad_reg || bad_reg == -2) return -1;
    switch (reg) {
    case 0x1310: *out = usb; break;
    case 0x110b: *out = path; break;
    case 0x1006: *out = charger; break;
    case 0x1007: *out = err; break;
    case 0x100d: *out = thermal; break;
    case 0x1307: *out = apsd; break;
    case 0x1308: *out = result; break;
    default: assert(false);
    }
    return 0;
}
static bool bq_read_sample(pclm10_bq_sample *out, bool dual) {
    assert(dual); ++gauge_calls; *out = {};
    if (!gauge_ok) return false;
    *out = seed; return true;
}
struct SweetBattery {
    bool fSpmiReady = true, fGaugeRequested = false, fHaveSample = false;
    bool fPowerKnown = false, fExternal = true, fCapable = true, fCharging = false;
    pclm10_bq_sample fSample = {};
    bool measured = false, current_valid = false;
    bool external = true, capable = true, charging = false, full = false;
    unsigned percent = 0, mv = 0, calls = 0;
    int ma = 0;
    void putBool(const char *, bool) {}
    void putNumber(const char *, unsigned) {}
    void publish(unsigned p, unsigned v, int a, bool ext, bool cap,
                 bool chg, bool f, bool valid, bool current) {
        percent = p; mv = v; ma = a; measured = valid; current_valid = current;
        external = ext; capable = cap; charging = chg; full = f; ++calls;
    }
    void poll(void);
};
'''
CASES = r'''
int main(void) {
    reset(); SweetBattery power; power.poll();
    assert(power.fPowerKnown && !power.external && !power.measured);
    assert(gauge_calls == 0 && power.percent == 100 && !power.full);
    usb = 0x10; power.poll();
    assert(power.external && power.capable && power.charging && !power.measured);
    usb = 0; power.poll(); assert(!power.external && !power.charging);

    reset(); usb = 0x10; bad_reg = 0x110b; SweetBattery path_fail; path_fail.poll();
    assert(path_fail.external && !path_fail.capable && !path_fail.charging);
    reset(); bad_reg = -2; SweetBattery unreadable; unreadable.poll();
    assert(!unreadable.fPowerKnown && !unreadable.measured && !unreadable.full);
    reset(); usb = 0x10; SweetBattery fresh; fresh.fGaugeRequested = true; fresh.poll();
    assert(fresh.measured && fresh.percent == 37 && fresh.mv == 4100);
    assert(fresh.current_valid && fresh.ma == 120 && gauge_calls == 1);
    gauge_ok = false; fresh.poll();
    assert(!fresh.measured && fresh.percent == 37 && fresh.mv == 4100);
    assert(!fresh.current_valid && fresh.ma == 0);
    gauge_calls = 0; result = 8; fresh.poll();
    assert(gauge_calls == 0 && !fresh.measured && fresh.percent == 37);

    reset(); usb = 0x10; seed.soc_percent = 0; SweetBattery empty;
    empty.fGaugeRequested = true; empty.poll();
    assert(empty.measured && empty.percent == 0 && !empty.full);
    reset(); usb = 0x10; charger = 5; seed.soc_percent = 98;
    SweetBattery terminate; terminate.fGaugeRequested = true; terminate.poll();
    assert(terminate.measured && terminate.percent == 98 && !terminate.full);
    seed.soc_percent = 100; terminate.poll(); assert(terminate.full);
    usb = 0; terminate.poll(); assert(!terminate.external && !terminate.full);

    reset(); usb = 0x10; seed.current_read_valid = false; SweetBattery no_current;
    no_current.fGaugeRequested = true; no_current.poll();
    assert(no_current.measured && !no_current.current_valid && no_current.ma == 0);
    reset(); usb = 0x10; apsd = 1; SweetBattery not_enumerated;
    not_enumerated.fGaugeRequested = true; not_enumerated.poll();
    assert(gauge_calls == 0 && !not_enumerated.measured);
    reset(); usb = 0x10; bad_reg = 0x1310; SweetBattery no_usb_sample;
    no_usb_sample.fGaugeRequested = true; no_usb_sample.poll();
    assert(gauge_calls == 0 && !no_usb_sample.fPowerKnown && !no_usb_sample.measured);
    puts("15 production poll scenarios passed");
}
'''


@unittest.skipUnless(sys.platform == "linux" and shutil.which("c++"),
                     "requires a native Linux C++ compiler and sanitizers")
class BatteryMeasurementGuardTests(unittest.TestCase):
    def test_production_poll_and_false_measurement_negative_control(self):
        with tempfile.TemporaryDirectory(prefix="renoace-battery-") as directory:
            tree = Path(directory)
            (tree / "iokit/Kernel/arm").mkdir(parents=True)
            apply_battery(tree)
            source = (tree / "iokit/Kernel/arm/SweetBattery.cpp").read_text()
            header = (tree / "iokit/Kernel/arm/pclm10_battery_gauge.h").read_text()
            start = header.index("struct pclm10_bq_sample {")
            structure = header[start:header.index("};", start) + 2]
            start = source.index("void\nSweetBattery::poll(void)")
            end = source.index("void\nSweetBattery::timerFired(", start)
            poll = source[start:end]
            anchor = "const bool measured = bq_ok;"
            self.assertEqual(poll.count(anchor), 1)
            for label in ("fixed", "bad"):
                body = poll if label == "fixed" else poll.replace(
                    anchor, "const bool measured = bq_ok || fPowerKnown;", 1)
                cpp = tree / (label + ".cpp")
                cpp.write_text(MOCK.replace("__SAMPLE_STRUCT__", structure) + body + CASES)
                binary = tree / label
                compile_result = subprocess.run(
                    ["c++", "-std=c++11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                     "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
                     str(cpp), "-o", str(binary)], capture_output=True, text=True)
                self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
                result = subprocess.run([str(binary)], capture_output=True, text=True)
                if label == "fixed":
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("15 production poll scenarios passed", result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("!power.measured", result.stderr)
                    self.assertNotIn("AddressSanitizer", result.stderr)
                    self.assertNotIn("runtime error:", result.stderr)
