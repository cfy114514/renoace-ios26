"""Exercise the patched production controller and adapter without phone access."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_gpu import apply_usb_recovery

MODULE = ROOT / "out/community-pclm10/qud-gpu"
FLAGS = ["-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
         "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
         "-fno-sanitize-recover=all"]

CASES = r'''
static void device(unsigned type) { event(1u | (type << 8)); }
static void descriptor(void) {
    setup(0x80, 6, 0x0100, 0, 18);
    not_ready(1, DEPEVT_STATUS_CONTROL_DATA);
    assert(eptrb(1)->size == 18 && dma[8192 + 4096] == 18);
    complete(1, 0);
    not_ready(0, DEPEVT_STATUS_CONTROL_STATUS);
    complete(0, 0);
}
static void enumerate(void) {
    device(DWC3_DEVT_USBRST); device(DWC3_DEVT_CONNECTDONE);
    assert(dwc3_poll(dev, 32) == 2);
    descriptor();
    setup(0, 5, 42, 0, 0); status_in(DWC3_TRBCTL_CONTROL_STATUS2);
    setup(0, 9, 1, 0, 0); status_in(DWC3_TRBCTL_CONTROL_STATUS2);
    setup(0x21, 0x22, 3, 0, 0); status_in(DWC3_TRBCTL_CONTROL_STATUS2);
    assert(dwc3_ready(dev));
}
int main(int argc, char **argv) {
    assert(argc == 2);
    regs[DWC3_GSNPSID / 4] = 0x3331310a;
    regs[DWC3_GUSB2PHYCFG(0) / 4] = (1u << 6) | (1u << 8);
    regs[DWC3_GHWPARAMS1 / 4] = 1u << 15;
    regs[DWC3_GHWPARAMS3 / 4] = (6 << 12) | (3 << 18);
    regs[DWC3_DSTS / 4] = DWC3_DSTS_DEVCTRLHLT;
    assert(dwc3_init(context, sizeof context, &platform, &identity,
                     dma, dma_bus, sizeof dma) == 0);
    assert(dwc3_start(dev) == 0);
    enumerate();
    if (!strcmp(argv[1], "plain-replug")) {
        device(DWC3_DEVT_DISCONN); assert(dwc3_poll(dev, 32) == 1);
        enumerate(); return 0;
    }
    if (!strcmp(argv[1], "in-data") || !strcmp(argv[1], "out-status")) {
        setup(0x80, 6, 0x0100, 0, 18);
        not_ready(1, DEPEVT_STATUS_CONTROL_DATA);
        if (!strcmp(argv[1], "out-status")) {
            complete(1, 0); not_ready(0, DEPEVT_STATUS_CONTROL_STATUS);
        }
    } else if (!strcmp(argv[1], "out-data")) {
        setup(0x21, 0x20, 0, 0, 7);
        not_ready(0, DEPEVT_STATUS_CONTROL_DATA);
    } else if (!strcmp(argv[1], "in-status")) {
        setup(0, 5, 10, 0, 0); not_ready(1, DEPEVT_STATUS_CONTROL_STATUS);
    }
    if (!strcmp(argv[1], "wrap")) {
        while (dev->event_offset != 4092) {
            event((31u << 1) | (DWC3_DEPEVT_XFERCOMPLETE << 6));
            assert(dwc3_poll(dev, 32) == 1);
        }
    }
    device(DWC3_DEVT_EVNTOVERFLOW);
    if (!strcmp(argv[1], "pending") || !strcmp(argv[1], "pending-arrives") ||
        !strcmp(argv[1], "pending-timeout")) {
        event((31u << 1) | (DWC3_DEPEVT_XFERCOMPLETE << 6));
        event((31u << 1) | (DWC3_DEPEVT_XFERCOMPLETE << 6));
    }
    if (!strcmp(argv[1], "oversized")) regs[DWC3_GEVNTCOUNT(0) / 4] = 4100;
    assert(dwc3_poll(dev, 32) == -7);
    unsigned resets_before = resets, generation = dwc3_rx_generation(dev);
    unsigned dropped_before = (unsigned)dwc3_dropped(dev);
    assert(dwc3_queue(dev, "old", 3) == 3);
    dev->zlp_pending = 1;
    uint8_t before[sizeof dma]; memcpy(before, dma, sizeof dma);
    if (!strcmp(argv[1], "halt-timeout")) fail_halt = 1;
    if (!strcmp(argv[1], "reset-timeout")) fail_reset = 1;
    if (!strcmp(argv[1], "command-timeout")) timeout_commands = 1;
    if (!strcmp(argv[1], "config-error")) fail_config_ep = 5;
    if (!strcmp(argv[1], "start-timeout")) stuck_restart = 1;
    if (!strcmp(argv[1], "pending-arrives")) pending_waves = 3;
    if (!strcmp(argv[1], "pending-timeout")) pending_waves = 20000;
    pending_gates_halt = 1;
    if (fail_halt || fail_reset || timeout_commands || fail_config_ep >= 0 ||
        stuck_restart || !strcmp(argv[1], "pending-timeout")) {
        assert(dwc3_recover(dev) < 0);
        assert(!dwc3_ready(dev) && dev->failed != 0);
        if (fail_halt || fail_reset || !strcmp(argv[1], "pending-timeout"))
            assert(!memcmp(before, dma, sizeof dma));
        if (fail_halt || !strcmp(argv[1], "pending-timeout")) {
            assert(resets == resets_before && dwc3_queued(dev) == 3);
        }
        if (stuck_restart) assert(!dev->running);
        return 0;
    }
    assert(dwc3_recover(dev) == 0);
    assert(resets == resets_before + 1 && producer == 0);
    assert(!dwc3_ready(dev) && !dev->configured && !dev->dtr);
    assert(dev->running && !dev->failed && !dev->zlp_pending);
    assert(regs[DWC3_DALEPENA / 4] == 3 && dev->event_offset == 0);
    assert(!dev->control_length && !dev->control_three_stage);
    assert(dwc3_rx_generation(dev) == generation + 1);
    assert(dwc3_queued(dev) == 0 && dwc3_dropped(dev) == dropped_before + 3);
    assert(dwc3_rx_pending(dev) == 0 && !(regs[DWC3_DCFG / 4] & DWC3_DCFG_DEVADDR_MASK));
    size_t size;
    const uint8_t *serial = dwc3_descriptor(dev, 3, 3, 0, &size);
    assert(size == 2 + 2 * strlen(identity.serial) && serial[2] == identity.serial[0]);
    enumerate();
    memcpy(dma + 8192 + 4 * 4096, "fresh!", 6);
    complete(4, 4096 - 6);
    char received[8] = {0};
    assert(dwc3_read(dev, received, sizeof received) == 6 && !memcmp(received, "fresh!", 6));
    assert(dwc3_queue(dev, "new", 3) == 3 && dwc3_poll(dev, 32) == 0);
    assert(eptrb(5)->size == 3 && !memcmp(dma + 8192 + 5 * 4096, "new", 3));
    complete(5, 0); assert(dwc3_queued(dev) == 0);
    return 0;
}
'''

ADAPTER = r'''
#include <assert.h>
#include <stdint.h>
#define QCOM_USB_DEBUG_ACTIVE 1
#define QCOM_USB_DEBUG_IO_FAILED 2
#define QCOM_USB_DEBUG_DEADLINE_EXPIRED 3
#define QCOM_USB_DEBUG_CORE_POLL_FAILED 4
static struct {
    struct { int phase, io_failed, core_result, error; unsigned poll_calls, last_poll_events; } status;
    int deadline_active, deadline_expired;
    void *core;
} native;
static unsigned usb_recoveries, recovery_calls;
static int poll_result, recover_result, poll_io_error, recover_io_error;
static void backlog_drain_owned(void) {}
static void loss_notice_owned(void) {}
static void buffer_status_owned(void) {}
static void usb_diag_update(void) {}
static int dwc3_poll(void *d, unsigned budget) {
    (void)d; assert(budget == 1); native.status.io_failed |= poll_io_error;
    return poll_result;
}
static int dwc3_recover(void *d) {
    (void)d; ++recovery_calls; native.status.io_failed |= recover_io_error;
    return recover_result;
}
__POLL__
int main(void) {
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    poll_result = -7; recover_result = 0; recover_io_error = 1;
    assert(poll_owned() == 0 && native.status.phase == QCOM_USB_DEBUG_IO_FAILED);
    assert(native.status.io_failed && usb_recoveries == 0);
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    native.status.io_failed = 0; recover_io_error = 0; recover_result = -4;
    assert(poll_owned() == 0 && native.status.core_result == -4);
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    native.status.io_failed = 1; recover_result = 0;
    assert(poll_owned() == 1 && !native.status.io_failed && usb_recoveries == 1);
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    usb_recoveries = 64; unsigned calls = recovery_calls;
    assert(poll_owned() == 0 && recovery_calls == calls);
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    native.status.io_failed = 0; poll_result = 0;
    assert(poll_owned() == 0 && recovery_calls == calls);
    /* An independent healthy controller, with no earlier failed recovery. */
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    native.status.core_result = 0;
    assert(poll_owned() == 1 && recovery_calls == calls);
}
'''

COMBINED = r'''
#define QCOM_USB_DEBUG_ACTIVE 1
#define QCOM_USB_DEBUG_IO_FAILED 2
#define QCOM_USB_DEBUG_DEADLINE_EXPIRED 3
#define QCOM_USB_DEBUG_CORE_POLL_FAILED 4
static struct {
    struct {
        int phase, io_failed, core_result, error;
        unsigned poll_calls, last_poll_events;
    } status;
    int deadline_active, deadline_expired;
    struct dwc3 *core;
} native;
static unsigned usb_recoveries;
static int deadline_fault, late_deadline_armed, inject_phy_failure;
static void backlog_drain_owned(void) {}
static void loss_notice_owned(void) {}
static void buffer_status_owned(void) {}
static void usb_diag_update(void) {}
static uint32_t callback_read(void *cookie, uint32_t reg) {
    if (deadline_fault) {
        native.status.io_failed = 1;
        return UINT32_MAX;
    }
    return read32(cookie, reg);
}
static void callback_write(void *cookie, uint32_t reg, uint32_t value) {
    if (deadline_fault || (inject_phy_failure && reg == DWC3_GUSB3PIPECTL(0))) {
        native.status.io_failed = 1;
        return;
    }
    write32(cookie, reg, value);
    if (late_deadline_armed && reg == DWC3_DALEPENA && value == 3)
        deadline_fault = 1;
}
__POLL__
int main(int argc, char **argv) {
    assert(argc == 2);
    regs[DWC3_GSNPSID / 4] = 0x3331310a;
    regs[DWC3_GHWPARAMS1 / 4] = 1u << 15;
    regs[DWC3_GHWPARAMS3 / 4] = (6u << 12) | (3u << 18);
    regs[DWC3_DSTS / 4] = DWC3_DSTS_DEVCTRLHLT;
    struct dwc3_platform actual = platform;
    actual.read32 = callback_read;
    actual.write32 = callback_write;
    assert(dwc3_init(context, sizeof context, &actual, &identity,
                     dma, dma_bus, sizeof dma) == 0);
    assert(dwc3_start(dev) == 0);
    enumerate();
    native.core = dev;
    native.status.phase = QCOM_USB_DEBUG_ACTIVE;
    device(DWC3_DEVT_EVNTOVERFLOW);
    unsigned before = resets;
    if (!strcmp(argv[1], "pending-gates-halt")) {
        event((31u << 1) | (DWC3_DEPEVT_XFERCOMPLETE << 6));
        event((31u << 1) | (DWC3_DEPEVT_XFERCOMPLETE << 6));
        pending_gates_halt = 1;
        pending_waves = 3;
        assert(poll_owned() == 1 && usb_recoveries == 1);
        assert(resets == before + 1 && !regs[DWC3_GEVNTCOUNT(0) / 4]);
    } else {
        if (!strcmp(argv[1], "restart-stays-halted")) stuck_restart = 1;
        else if (!strcmp(argv[1], "late-deadline-retry")) late_deadline_armed = 1;
        else {
            assert(!strcmp(argv[1], "partial-mmio-retry"));
            inject_phy_failure = 1;
        }
        assert(poll_owned() == 0 && native.status.phase == QCOM_USB_DEBUG_IO_FAILED);
        assert(native.status.core_result < 0 && !usb_recoveries);
        if (stuck_restart || late_deadline_armed) assert(dev->failed && !dev->running);
        stuck_restart = deadline_fault = late_deadline_armed = inject_phy_failure = 0;
        /* Mirror the existing write retry, without changing controller state. */
        native.status.io_failed = 0;
        native.status.phase = QCOM_USB_DEBUG_ACTIVE;
        unsigned retry_resets = resets;
        assert(poll_owned() == 1 && usb_recoveries == 1);
        assert(resets == retry_resets + 1);
    }
    assert(native.status.phase == QCOM_USB_DEBUG_ACTIVE && !native.status.io_failed);
    assert(!native.status.core_result && dev->running && !dev->failed);
    assert(!(regs[DWC3_DSTS / 4] & DWC3_DSTS_DEVCTRLHLT));
    assert(!dwc3_ready(dev));
    enumerate();
    assert(dwc3_ready(dev));
    return 0;
}
'''


class UsbPatchReplayTests(unittest.TestCase):
    def test_windows_overlay_replays_both_usb_repairs(self):
        with tempfile.TemporaryDirectory() as directory:
            xnu = Path(directory)
            for name in ("usb/Dwc3.c", "usb/Dwc3.h", "kernel/QcomXnuUsbDebug.c"):
                target = xnu / "pexpert/qcom_usb_debug" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                data = (MODULE / name).read_bytes().replace(b"\r\n", b"\n")
                target.write_bytes(data.replace(b"\n", b"\r\n"))
            apply_usb_recovery(xnu)
            source = xnu / "pexpert/qcom_usb_debug/kernel/QcomXnuUsbDebug.c"
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                             "8eecc180497559e93f0be1468c483409de24be5ece7c8957deb40140ee59d200")


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"),
                     "requires Linux compiler and ASan/UBSan")
class UsbRecoveryTests(unittest.TestCase):
    def test_production_controller_and_adapter_recovery(self):
        self.assertEqual(hashlib.sha256((MODULE / "usb/Dwc3.c").read_bytes()).hexdigest(),
                         "712355058340360eaf22529a803faf75953296739ec701d363cc59e9c8da4f73")
        fixture = (MODULE / "tests/test_dwc3.c").read_text()
        model = fixture.split("static void descriptor_tests(void)", 1)[0]
        model = model.replace("static int timeout_commands;", """
static int timeout_commands, fail_halt, fail_reset, pending_gates_halt, stuck_restart;
static int fail_config_ep = -1;
static unsigned resets, pending_waves;""", 1)
        old_read = "static uint32_t read32(void *c, uint32_t reg) { (void)c; assert(reg < sizeof(regs)); return regs[reg / 4]; }"
        self.assertEqual(model.count(old_read), 1)
        model = model.replace(old_read, """static uint32_t read32(void *c, uint32_t reg) {
    (void)c; assert(reg < sizeof(regs));
    if (reg == DWC3_DSTS && pending_gates_halt && !fail_halt &&
        !(regs[DWC3_DCTL / 4] & DWC3_DCTL_RUN_STOP) && !regs[DWC3_GEVNTCOUNT(0) / 4])
        regs[DWC3_DSTS / 4] |= DWC3_DSTS_DEVCTRLHLT;
    return regs[reg / 4];
}""", 1)
        model = model.replace(
            "if (reg == DWC3_GEVNTCOUNT(0)) { regs[reg / 4] -= value; return; }",
            """if (reg == DWC3_GEVNTCOUNT(0)) {
        regs[reg / 4] -= value;
        if (pending_gates_halt && !(regs[DWC3_DCTL / 4] & DWC3_DCTL_RUN_STOP) &&
            !regs[reg / 4] && pending_waves) {
            regs[reg / 4] = 4; --pending_waves;
        }
        return;
    }""", 1)
        model = model.replace("regs[reg / 4] &= ~DWC3_DCTL_CSFTRST;",
                              "if (!fail_reset) regs[reg / 4] &= ~DWC3_DCTL_CSFTRST;", 1)
        model = model.replace("if (value & DWC3_DCTL_CSFTRST) producer = 0;",
                              "if ((value & DWC3_DCTL_CSFTRST) && !fail_reset) { producer = 0; ++resets; }", 1)
        model = model.replace(
            "if (value & DWC3_DCTL_RUN_STOP) regs[DWC3_DSTS / 4] &= ~DWC3_DSTS_DEVCTRLHLT;",
            "if (value & DWC3_DCTL_RUN_STOP) { if (!stuck_restart) regs[DWC3_DSTS / 4] &= ~DWC3_DSTS_DEVCTRLHLT; }", 1)
        model = model.replace("else regs[DWC3_DSTS / 4] |= DWC3_DSTS_DEVCTRLHLT;",
                              """else if (!fail_halt &&
            (!pending_gates_halt || !regs[DWC3_GEVNTCOUNT(0) / 4]))
            regs[DWC3_DSTS / 4] |= DWC3_DSTS_DEVCTRLHLT;""", 1)
        model = model.replace("regs[reg / 4] = cmd;", """regs[reg / 4] = cmd;
        if (cmd == DWC3_DEPCMD_SETEPCONFIG && (int)ep == fail_config_ep) {
            regs[reg / 4] |= 1u << 12; return;
        }""", 1)
        cases = ("plain-replug", "setup", "in-data", "out-data", "in-status",
                 "out-status", "pending", "wrap", "oversized", "halt-timeout",
                 "reset-timeout", "command-timeout", "config-error",
                 "pending-arrives", "pending-timeout", "start-timeout")
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:halt_on_error=1",
                   UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        with tempfile.TemporaryDirectory(prefix="renoace-usb-") as name:
            temporary = Path(name)
            prepared = temporary / "prepared/pexpert/qcom_usb_debug"
            for filename in ("usb/Dwc3.c", "usb/Dwc3.h", "kernel/QcomXnuUsbDebug.c"):
                path = prepared / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((MODULE / filename).read_bytes())
            apply_usb_recovery(temporary / "prepared")
            for label, source in (("old", MODULE), ("fixed", prepared)):
                work = temporary / label
                (work / "usb").mkdir(parents=True)
                for filename in ("Dwc3.c", "Dwc3.h"):
                    (work / "usb" / filename).write_bytes((source / "usb" / filename).read_bytes())
                (work / "usb/Dwc3Regs.h").write_bytes((MODULE / "usb/Dwc3Regs.h").read_bytes())
                c = work / "model.c"
                c.write_text(model + '\n#include "usb/Dwc3.c"\n' + CASES)
                executable = work / "model"
                result = subprocess.run(["cc", *FLAGS, "-I", str(work), str(c), "-o",
                                         str(executable)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                for case in cases:
                    result = subprocess.run([str(executable), case], env=env,
                                            capture_output=True, text=True, timeout=10)
                    if label == "old" and case != "plain-replug":
                        self.assertNotEqual(result.returncode, 0, case)
                        self.assertIn("Assertion", result.stderr, (case, result.stderr))
                        self.assertNotIn("AddressSanitizer", result.stderr)
                        self.assertNotIn("runtime error:", result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, (label, case, result.stderr))
                adapter = (source / "kernel/QcomXnuUsbDebug.c").read_text()
                start = adapter.index("static int poll_owned(void)")
                poll = adapter[start:adapter.index("static uint64_t control_mix(", start)]
                c.write_text(ADAPTER.replace("__POLL__", poll))
                result = subprocess.run(["cc", *FLAGS, str(c), "-o", str(executable)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                result = subprocess.run([str(executable)], env=env, capture_output=True,
                                        text=True, timeout=10)
                if label == "old":
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Assertion", result.stderr)
                    self.assertNotIn("AddressSanitizer", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                if label == "fixed":
                    # Freeze52 is the reviewed production source, not a fake core.
                    reviewed = ROOT / "out/community-pclm10/usb-recovery52/pexpert/qcom_usb_debug"
                    for version, combined_source in (("reviewed52", reviewed), ("fixed53", prepared)):
                        for filename in ("Dwc3.c", "Dwc3.h"):
                            (work / "usb" / filename).write_bytes(
                                (combined_source / "usb" / filename).read_bytes())
                        adapter = (combined_source / "kernel/QcomXnuUsbDebug.c").read_text()
                        start = adapter.index("static int poll_owned(void)")
                        poll = adapter[start:adapter.index("static uint64_t control_mix(", start)]
                        c.write_text(model + '\n#include "usb/Dwc3.c"\n' +
                                     CASES.replace("int main(", "int controller_cases(") +
                                     COMBINED.replace("__POLL__", poll))
                        result = subprocess.run(["cc", *FLAGS, "-I", str(work), str(c),
                                                 "-o", str(executable)], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        for case in ("pending-gates-halt", "restart-stays-halted",
                                     "late-deadline-retry", "partial-mmio-retry"):
                            result = subprocess.run([str(executable), case], env=env,
                                                    capture_output=True, text=True, timeout=10)
                            if version == "reviewed52":
                                self.assertNotEqual(result.returncode, 0, case)
                                self.assertIn("Assertion", result.stderr, (case, result.stderr))
                                self.assertNotIn("AddressSanitizer", result.stderr)
                                self.assertNotIn("runtime error:", result.stderr)
                            else:
                                self.assertEqual(result.returncode, 0, (case, result.stderr))
            print("16 controller,6 adapter and4 real controller/adapter cases passed; original and52 negative controls reproduced")
