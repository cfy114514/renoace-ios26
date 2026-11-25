"""Replay the frozen writer candidate without modifying active prepared trees."""
import ast
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "out/community-pclm10/gpu-userland-canvas-writer-sync"
XNU = Path("out/community-pclm10/xnu-gpu")
MESA = Path("out/community-pclm10/mesa-85fda3b3")
FRONTEND = Path("references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm")
ABI = Path("device/renoace/kernel-builder/NativeAdrenoABI.h")
PATCHES = ROOT / FRONTEND.parent / "bridge/patches"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GPU = load("writer_gpu_builder", ROOT / ABI.parent / "build-gpu-userland.py")
PREP = load("writer_gpu_preparer", ROOT / "tools/prepare_renoace_gpu.py")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest():
    return json.loads((FROZEN / "manifest.json").read_text())


def mesa_source():
    return deepcopy(json.loads((ROOT / "out/community-pclm10/metal2-prepared-sources.json")
                              .read_text())["sources"][1])


def copy_base(destination, prefix):
    for item in manifest()["files"]:
        relative = Path(item["path"])
        if relative.is_relative_to(prefix):
            target = destination / relative.relative_to(prefix)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FROZEN / "base" / relative, target)


def replay_fixture(destination):
    """Feed the existing production tests the actual canonical replay outputs."""
    for prefix, kind in ((XNU, "xnu"), (MESA, "mesa")):
        tree = destination / prefix
        copy_base(tree, prefix)
        if kind == "xnu":
            PREP.apply_surface_writer_sync(tree, kind)
        else:
            GPU.prepare_turnip_writer_sync(tree, mesa_source())
    for relative in (FRONTEND, ABI):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)


class WriterReplayTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="writer-replay-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def test_split_patches_are_exact_frozen_hunks(self):
        frozen = FROZEN / "writer-sync.patch"
        self.assertEqual(sha(frozen),
                         "ffd5f841936a4f599099cfbb6db48916542a43e04c025beacb0ebeef18b3f1b5")
        parts = frozen.read_text().split("diff --git ")[1:]
        for prefix, kind in ((XNU, "xnu"), (MESA, "mesa")):
            selected = []
            for part in parts:
                name = part.splitlines()[0].split(" b/", 1)[0][2:]
                if Path(name).is_relative_to(prefix):
                    text = "diff --git " + part
                    selected.append(text.replace("a/" + prefix.as_posix() + "/", "a/")
                                    .replace("b/" + prefix.as_posix() + "/", "b/"))
            self.assertEqual((PATCHES / kind / "0104-iosurface-writer-sync.patch").read_text(),
                             "".join(selected))

    def test_xnu_replay_matches_frozen_and_is_repeatable(self):
        copy_base(self.directory, XNU)
        PREP.apply_surface_writer_sync(self.directory, "xnu")
        for item in manifest()["files"]:
            relative = Path(item["path"])
            if relative.is_relative_to(XNU):
                target = self.directory / relative.relative_to(XNU)
                self.assertEqual(target.read_bytes(), (FROZEN / "modified" / relative).read_bytes())
        before = {p: sha(p) for p in self.directory.rglob("*") if p.is_file()}
        PREP.apply_surface_writer_sync(self.directory, "xnu")
        self.assertEqual(before, {p: sha(p) for p in before})

    def test_bad_xnu_hunk_rejected_before_any_replay(self):
        copy_base(self.directory, XNU)
        header = self.directory / "iokit/Kernel/arm/SweetSurface.h"
        header.write_text("unrecognized input\n")
        before = {p: sha(p) for p in self.directory.rglob("*") if p.is_file()}
        with self.assertRaises(subprocess.CalledProcessError):
            PREP.apply_surface_writer_sync(self.directory, "xnu")
        self.assertEqual(before, {p: sha(p) for p in before})
        with self.assertRaises(ValueError):
            PREP.apply_surface_writer_sync(self.directory, "other")

    def test_prepare_calls_plane_then_actual_writer_replay(self):
        copy_base(self.directory, XNU)
        surface = self.directory / "iokit/Kernel/arm/SweetSurface.cpp"
        surface.write_text(surface.read_text().replace("put32(p, 0x10, pl->bytesPerRow);",
                                                      "put32(p, 0x08, pl->bytesPerRow);"))
        (surface.parent / "SweetKeyStore.cpp").write_text(
            "\t\targs->structureOutputDescriptor->writeBytes(0, buf, len);\n")
        community, flame = self.directory / "community", self.directory / "flame"
        real_run = subprocess.run

        def run(args, **kwargs):
            if str(args[0]) == str(sys.executable):
                return subprocess.CompletedProcess(args, 0)
            return real_run(args, **kwargs)

        def head(args, **kwargs):
            return PREP.COMMUNITY_SHA if args[2] == str(community) else PREP.FLAME_SHA

        proxy = types.SimpleNamespace(run=run, check_output=head)
        with patch.object(PREP, "subprocess", proxy), \
                patch.object(PREP, "apply_board"), patch.object(PREP, "apply_display"), \
                patch.object(PREP, "apply_cpu_clock"), patch.object(PREP, "apply_network_privileges"), \
                patch.object(PREP, "apply_wifi_link_events"), \
                patch.dict(sys.modules, {"prepare_renoace_ui": types.SimpleNamespace(prepare=lambda _: None)}):
            PREP.prepare(self.directory, community, flame, self.directory / "qud")
        self.assertEqual(surface.read_text(),
                         (FROZEN / "modified" / XNU / "iokit/Kernel/arm/SweetSurface.cpp").read_text())

    def test_turnip_replay_preserves_manifest_and_repeats(self):
        copy_base(self.directory, MESA)
        source = mesa_source()
        expected = deepcopy(source)
        GPU.prepare_turnip_writer_sync(self.directory, source)
        expected["modified_and_added_files"][GPU.WRITER_SYNC_SOURCE] = GPU.WRITER_SYNC_AFTER
        record = source["patches"][-1]
        self.assertEqual(record, {"patch": "references/ios-flame/phone/metal2/bridge/patches/mesa/0104-iosurface-writer-sync.patch",
                                  "source_sha256": sha(ROOT / record["patch"]),
                                  "applied_sha256": sha(ROOT / record["patch"])})
        expected["patches"].append(record)
        self.assertEqual(source, expected)
        self.assertEqual((self.directory / GPU.WRITER_SYNC_SOURCE).read_bytes(),
                         (FROZEN / "modified" / MESA / GPU.WRITER_SYNC_SOURCE).read_bytes())
        GPU.prepare_turnip_writer_sync(self.directory, source)
        self.assertEqual(source, expected)
        historical = mesa_source()
        GPU.prepare_turnip_writer_sync(self.directory, historical)
        self.assertEqual(historical, expected)

    def test_turnip_rejects_unknown_inputs_without_mutation(self):
        copy_base(self.directory, MESA)
        target = self.directory / GPU.WRITER_SYNC_SOURCE
        before = target.read_bytes()
        for kind in ("head", "recorded-source", "actual-source", "patch-record"):
            with self.subTest(kind=kind):
                source = mesa_source()
                if kind == "head":
                    source["head"] = "unknown"
                elif kind == "recorded-source":
                    source["modified_and_added_files"][GPU.WRITER_SYNC_SOURCE] = "0" * 64
                elif kind == "actual-source":
                    target.write_bytes(before + b"\n")
                else:
                    source["patches"].append({"patch": "references/ios-flame/phone/metal2/bridge/patches/mesa/0104-iosurface-writer-sync.patch",
                                               "source_sha256": "bad", "applied_sha256": "bad"})
                unchanged, content = deepcopy(source), target.read_bytes()
                with self.assertRaises(ValueError):
                    GPU.prepare_turnip_writer_sync(self.directory, source)
                self.assertEqual(source, unchanged)
                self.assertEqual(target.read_bytes(), content)
                target.write_bytes(before)

    def test_turnip_lf_baseline_replays_to_identical_candidate(self):
        copy_base(self.directory, MESA)
        target = self.directory / GPU.WRITER_SYNC_SOURCE
        target.write_bytes(target.read_bytes().replace(b"\r\n", b"\n"))
        source = mesa_source()
        source["modified_and_added_files"][GPU.WRITER_SYNC_SOURCE] = sha(target)
        self.assertEqual(sha(target), GPU.WRITER_SYNC_BASELINES[1])
        GPU.prepare_turnip_writer_sync(self.directory, source)
        self.assertEqual(sha(target), GPU.WRITER_SYNC_AFTER)

    def test_full_builder_validates_then_replays_before_compiling(self):
        runtime, mesa = self.directory / "runtime", self.directory / "mesa"
        runtime.mkdir()
        (runtime / "source.rs").write_text("// bounded build boundary fixture\n")
        copy_base(mesa, MESA)
        sources = [{"directory": str(runtime), "head": GPU.PINS[0],
                    "modified_and_added_files": {"source.rs": sha(runtime / "source.rs")}},
                   {"directory": str(mesa), "head": GPU.PINS[1], "patches": [],
                    "modified_and_added_files": {GPU.WRITER_SYNC_SOURCE: GPU.WRITER_SYNC_BEFORE}}]
        metadata = self.directory / "metal2-prepared-sources.json"
        metadata.write_text(json.dumps({"sources": sources}))
        disk_before = metadata.read_bytes()
        actual_replay, seen = GPU.prepare_turnip_writer_sync, []

        class Replayed(Exception):
            pass

        def replay(tree, source):
            actual_replay(tree, source)
            seen.append(deepcopy(source))
            raise Replayed

        with patch.object(GPU, "BASE", self.directory), \
                patch.object(GPU.subprocess, "check_output", return_value=GPU.SDK_PIN), \
                patch.object(GPU, "prepare_turnip_writer_sync", side_effect=replay):
            for _ in range(2):
                with self.assertRaises(Replayed):
                    GPU.build(self.directory / "iPhoneOS16.5.sdk", self.directory / "unused")
            self.assertEqual(len(seen), 2)
            (runtime / "source.rs").write_text("unexpected change\n")
            with self.assertRaisesRegex(ValueError, "prepared GPU source changed"):
                GPU.build(self.directory / "iPhoneOS16.5.sdk", self.directory / "unused")
            self.assertEqual(len(seen), 2)
        self.assertEqual(metadata.read_bytes(), disk_before)
        self.assertFalse((self.directory / "unused").exists())

    def test_canonical_frontend_retains_six_phases_and_prepares(self):
        record = json.loads((ROOT / "out/community-pclm10/agent-writer-sync-review/canonical-replay.json").read_text())
        for name, digest in record["protected_sources"].items():
            self.assertEqual(sha(ROOT / name), digest)
        for name, item in record["patched_canonical_files"].items():
            self.assertEqual(sha(ROOT / name), item["after"])
        (self.directory / "bridge").mkdir()
        shutil.copyfile(ROOT / FRONTEND.parent / "bridge/NativeMetalObjects.h",
                        self.directory / "bridge/NativeMetalObjects.h")
        shutil.copyfile(ROOT / FRONTEND, self.directory / FRONTEND.name)
        output = self.directory / "prepared" / FRONTEND.name
        output.parent.mkdir()
        GPU.prepare_native_frontend(self.directory / FRONTEND.name, output)
        text = output.read_text()
        self.assertIn("nmb_device_draw_wall_stats(gDevice,phases)", text)
        self.assertIn("[_writerSurfaces addObject:a.resolveTexture]", text)
        self.assertIn("pclm10_trace_canvas(texture", text)

    def test_kernel_input_hashes_cover_changed_headers_and_accelerator(self):
        tree = ast.parse((ROOT / ABI.parent / "build.py").read_text())
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                    and isinstance(n.targets[0], ast.Subscript)
                    and isinstance(n.targets[0].slice, ast.Constant)
                    and n.targets[0].slice.value == "drivers")
        expression = compile(ast.Expression(node.value), "actual driver input comprehension", "eval")
        names = ast.literal_eval(node.value.generators[0].iter)
        required = ("iokit/Kernel/arm/SweetSurface.h", "iokit/Kernel/arm/SweetAccelerator.cpp",
                    "iokit/Kernel/arm/SweetGPUABI.h")
        for name in names:
            path = self.directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        context = {"hashlib": hashlib, "xnu": self.directory}
        before = eval(expression, context)
        for name in required:
            self.assertIn(name, before)
            (self.directory / name).write_text("changed " + name)
        after = eval(expression, context)
        self.assertEqual({name for name in before if before[name] != after[name]}, set(required))

    def test_cpu_topology_hashes_present_files_and_skips_absent(self):
        tree = ast.parse((ROOT / ABI.parent / "build.py").read_text())
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                    and isinstance(n.targets[0], ast.Subscript)
                    and isinstance(n.targets[0].slice, ast.Constant)
                    and n.targets[0].slice.value == "cpu_topology")
        expression = compile(ast.Expression(node.value), "actual CPU input comprehension", "eval")
        names = ast.literal_eval(node.value.generators[0].iter)
        self.assertEqual(set(names), {"pexpert/pexpert/arm64/SWEET.h",
                         "pexpert/pexpert/arm64/board_config.h", "osfmk/arm64/proc_reg.h",
                         "osfmk/arm64/machine_routines.c", "iokit/Kernel/arm/SweetCPU.cpp"})
        for name in names:
            self.assertTrue((ROOT / XNU / name).is_file(), name)
        context = {"hashlib": hashlib, "xnu": self.directory}
        self.assertEqual(eval(expression, context), {})
        target = self.directory / names[0]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"topology fixture")
        self.assertEqual(eval(expression, context), {names[0]: sha(target)})
        target.write_bytes(b"changed topology fixture")
        self.assertEqual(eval(expression, context), {names[0]: sha(target)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
