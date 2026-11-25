"""Execute the prepared station worker, callback and Apple80211 event encoder."""
import ast
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_gpu import apply_wifi_link_events

CC = os.environ.get("CC", "cc")
FILES = ("bsd/dev/flame_sta.c", "bsd/dev/redwood_sta.c", "bsd/sys/redwood_sta.h",
         "bsd/dev/redwood_apple80211.c")


def pinned_sources(path):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    for number in ("0123", "0124"):
        patch, = (ROOT / "references/ios-flame/xnu/patches").glob(number + "-*.patch")
        subprocess.run(["git", "-C", str(path), "apply", "--whitespace=nowarn",
                        *["--include=" + name for name in FILES], str(patch)], check=True)


def function(text, name):
    start = text.index("\n" + name + "(") + 1
    body = text.index("{", start)
    end = text.index("\n}", body) + 2
    return text[start:end]


@unittest.skipUnless(shutil.which(CC), "requires a native C compiler")
class WifiLinkEventsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="renoace-link-events-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path = Path(cls.temp.name)
        pinned_sources(cls.path)
        apply_wifi_link_events(cls.path)
        station = (cls.path / FILES[1]).read_text()
        station = re.sub(r"^#include .*\n", "", station, flags=re.M)
        (cls.path / "station-under-test.c").write_text(station)
        flame = (cls.path / FILES[0]).read_text()
        bss = flame[flame.index("struct flame_wlan_bss {"):flame.index("\nextern void (*flame_wlan_ready_hook)")]
        (cls.path / "radio-types.h").write_text(bss)
        callback = "static void\n" + function(flame, "sta_state")
        callback += "\nstatic void\n" + function(flame, "sta_link_changed")
        (cls.path / "radio-under-test.c").write_text(callback)
        apple = (cls.path / FILES[3]).read_text()
        start = apple.index("struct apple80211_link_changed {")
        layout = apple[start:apple.index("};", start) + 2]
        start = apple.index("enum { EVENT_POWER_CHANGED")
        layout += "\n" + apple[start:apple.index("};", start) + 2]
        (cls.path / "event-types.h").write_text(layout)
        (cls.path / "event-under-test.c").write_text(
            "void\n" + function(apple, "redwood_apple80211_event"))
        fixture = ROOT / "tools/tests/fixtures/renoace_wifi_link_events.c"
        cls.command = [CC, "-std=c11", "-D_DEFAULT_SOURCE", "-O1", "-g",
                       "-Wall", "-Wextra", "-Werror", "-pthread",
                       "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
                       "-I", str(cls.path), "-I", str(cls.path / "bsd"),
                       str(fixture), "-o", str(cls.path / "test")]
        subprocess.run(cls.command, check=True)

    def test_observed_link_transitions_and_request_completions(self):
        for case in ("auto", "manual", "failed-join", "late-completion",
                     "leave", "power", "unknown-signal", "concurrent"):
            with self.subTest(case=case):
                subprocess.run([str(self.path / "test"), case], check=True,
                               capture_output=True, text=True, timeout=20)

    def test_old_callback_fails_auto_association_regression(self):
        path = self.path / "radio-under-test.c"
        source = path.read_text()
        try:
            path.write_text(source.replace(
                "\tredwood_sta_link_changed(up ? 1 : ECONNRESET);",
                "\tif (!up && sta_last_error == 0) redwood_sta_lost(ECONNRESET);"))
            command = self.command[:-1] + [str(self.path / "old-callback")]
            subprocess.run(command, check=True)
            failed = subprocess.run([str(self.path / "old-callback"), "auto"],
                                    capture_output=True, text=True, timeout=20)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("links == 1", failed.stderr)
        finally:
            path.write_text(source)


class WifiLinkPreparationTests(unittest.TestCase):
    def test_only_three_sources_change_and_join_completion_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="renoace-link-prepare-") as directory:
            path = Path(directory)
            pinned_sources(path)
            before = {name: (path / name).read_text() for name in FILES}
            apply_wifi_link_events(path)
            after = {name: (path / name).read_text() for name in FILES}
            self.assertEqual({name for name in FILES if before[name] != after[name]}, set(FILES[:3]))
            join_done = "redwood_apple80211_event(REDWOOD_STA_JOIN_DONE, error);"
            self.assertEqual(before[FILES[1]].count(join_done), 1)
            self.assertEqual(after[FILES[1]].count(join_done), 1)
            self.assertEqual(after[FILES[1]].count("redwood_apple80211_event(REDWOOD_STA_LINK,"), 1)
            self.assertNotIn("REDWOOD_STA_JOIN_DONE", after[FILES[0]])
            with self.assertRaisesRegex(ValueError, "expected one exact anchor"):
                apply_wifi_link_events(path)

    def test_prepare_calls_helper_and_build_inputs_cover_changed_sources(self):
        tree = ast.parse((ROOT / "tools/prepare_renoace_gpu.py").read_text())
        prepare, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "prepare"]
        self.assertEqual(sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                             and n.func.id == "apply_wifi_link_events"
                             for n in ast.walk(prepare)), 1)
        tree = ast.parse((ROOT / "device/renoace/kernel-builder/build.py").read_text())
        drivers, = [n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant)
                            and t.slice.value == "drivers" for t in n.targets)]
        names = ast.literal_eval(drivers.generators[0].iter)
        self.assertTrue(set(FILES[:3]).issubset(names))
        expression = compile(ast.Expression(drivers), "<actual builder driver inputs>", "eval")
        with tempfile.TemporaryDirectory(prefix="renoace-link-inputs-") as directory:
            xnu = Path(directory)
            for name in names:
                target = xnu / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"before")
            environment = {"hashlib": hashlib, "xnu": xnu}
            before = eval(expression, environment)
            for name in FILES[:3]:
                (xnu / name).write_bytes(b"changed")
                after = eval(expression, environment)
                self.assertEqual({key for key in names if after[key] != before[key]}, {name})
                (xnu / name).write_bytes(b"before")


if __name__ == "__main__":
    unittest.main()
