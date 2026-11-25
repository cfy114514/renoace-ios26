from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from tools.renoace_recovery_power import main, wall_diagnostics, wall_worker


class RecoveryWallDiagnosticsTest(unittest.TestCase):
    def test_launch_timeout_checks_same_worker_without_waiting_for_first_sample(self):
        session = "0123456789abcdef"
        output = StringIO()
        calls = []

        def adb(*args):
            self.assertEqual(output.getvalue(), session + "\n")
            self.assertEqual(args[:3], ("-t", "17", "shell"))
            command = args[3]
            self.assertIn("/tmp/renoace-wall-" + session, command)
            self.assertIn('getprop ro.bootmode)" = recovery', command)
            calls.append(command)
            if len(calls) == 1:
                self.assertNotIn("grep -qx END_SAMPLE", command)
                raise RuntimeError("ADB timed out")
            return "started\n"

        with (
            patch("sys.argv", ["collector", "--arm-wall-diagnostics"]),
            patch("tools.renoace_recovery_power.secrets.token_hex", return_value=session),
            patch("tools.renoace_recovery_power.recovery_shell",
                  return_value=(("-t", "17"), "recovery")) as recovery_shell,
            patch("tools.renoace_recovery_power.adb", side_effect=adb),
            redirect_stdout(output),
        ):
            main()

        recovery_shell.assert_called_once_with()
        self.assertEqual(len(calls), 2)
        self.assertIn("nohup sh -c", calls[0])
        self.assertIn("kill -0", calls[1])
        self.assertNotIn("nohup", calls[1])

    def test_correlates_sampled_drop_with_kernel_records(self):
        samples = [
            {"uptime": "10.00 30.00", "usb.present": "1", "battery.status": "Charging"},
            {"uptime": "15.00 45.00", "usb.present": "1", "battery.status": "Not charging",
             "battery.notify_code": "8"},
        ]
        report = wall_diagnostics(samples, """\
[    9.000000] old usbin-plugin detached
[   11.000000] APSD=DCP PD=0
[   12.000000] unrelated message
[   13.000000] [OPLUS_CHG][oppo_chg_print_log] CHGR[ 1 ], GAUGE[ 540 ], STATUS[ 0x0 / 0 / 0 / 3 / 1 / 0x9 ]
[   15.000000] usbin-plugin detached
[   15.010000] usbin-plugin attached

DMESG_EXIT=0
""")
        kernel = report["kernel_log"]
        self.assertEqual(kernel["oldest_uptime_seconds"], 9.0)
        self.assertEqual([e["uptime_seconds"] for e in kernel["events"]], [11, 13, 15])
        status = kernel["events"][1]["pinned_vendor_status"]
        self.assertEqual(status["stop_voter"]["flags"], ["battery_temperature"])
        self.assertEqual(status["notify_code"]["unknown_mask"], 1)
        self.assertEqual(report["sampled_transitions"][0]["key"], "battery.status")
        self.assertEqual(report["sampled_notifications_pinned_vendor"][0]["flags"],
                         ["battery_overtemperature"])
        self.assertEqual(wall_diagnostics(samples, "\nDMESG_EXIT=1\n")["kernel_log"],
                         {"exit_status": 1, "oldest_uptime_seconds": None, "events": []})
        self.assertNotIn("dmesg", wall_worker(5))
        self.assertIn("charge_timeout notify_code input_suspend", wall_worker(5, diagnostic=True))
