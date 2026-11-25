"""Integration checks for the approved 0102 patch and its frozen archive inputs."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "out/community-pclm10"
OUT = BASE / "gpu-runtime-empty-retain-20261114"
REL = "crates/metal2vulkan-runtime/src/argument_table.rs"
PATCH = "references/ios-flame/phone/metal2/bridge/patches/0102-empty-argument-retain.patch"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class EmptyArgumentRetainIntegrationTests(unittest.TestCase):
    def test_canonical_patch_is_the_reviewed_five_line_change(self):
        candidate = BASE / "agent-performance-analysis/empty-argument-retain"
        expected = json.loads((candidate / "manifest.json").read_text())
        self.assertEqual(sha(ROOT / PATCH), expected["patch_sha256"])
        patch = (ROOT / PATCH).read_text()
        self.assertEqual(sum(line.startswith("+") and not line.startswith("+++")
                             for line in patch.splitlines()), 5)
        self.assertEqual(sum(line.startswith("-") and not line.startswith("---")
                             for line in patch.splitlines()), 0)
        self.assertEqual(sha(OUT / "inputs/argument_table.before.rs"),
                         expected["base_sha256"])
        self.assertEqual(sha(BASE / "metal2vulkan-720ef1ce" / REL),
                         expected["patched_sha256"])

    def test_prepared_manifest_changes_only_the_assigned_patch_and_source(self):
        before = json.loads((OUT / "inputs/metal2-prepared-sources.before.json").read_text())
        after = json.loads((BASE / "metal2-prepared-sources.json").read_text())
        runtime = after["sources"][0]
        records = [p for p in runtime["patches"] if p["patch"] == PATCH]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0], {"patch": PATCH, "source_sha256": sha(ROOT / PATCH),
                                     "applied_sha256": sha(ROOT / PATCH)})
        self.assertEqual(runtime["modified_and_added_files"][REL],
                         sha(BASE / "metal2vulkan-720ef1ce" / REL))
        runtime["patches"].remove(records[0])
        del runtime["modified_and_added_files"][REL]
        self.assertEqual(after, before)

    def test_frozen_inputs_and_historical_manifests_are_unchanged(self):
        inputs = json.loads((OUT / "inputs.json").read_text())
        for name, expected in inputs["files"].items():
            self.assertEqual(sha(OUT / name), expected, name)
        history = json.loads((OUT / "inputs/historical-manifests.json").read_text())
        for name, expected in history.items():
            self.assertEqual(sha(ROOT / name), expected, name)
        self.assertEqual(sha(OUT / "inputs/runtime/src/argument_table.rs"),
                         sha(BASE / "metal2vulkan-720ef1ce" / REL))

    def test_source_ids_match_the_full_runtime_before_and_after_the_patch(self):
        runtime = OUT / "inputs/runtime"
        files = [Path("Cargo.toml"), Path("build.rs")]
        files += [p.relative_to(runtime) for p in (runtime / "src").rglob("*") if p.is_file()]
        before, after = hashlib.sha256(), hashlib.sha256()
        # Rust Path ordering compares case-sensitive components, also on this Windows host.
        for rel in sorted(files, key=lambda p: p.parts):
            content = (runtime / rel).read_bytes()
            old = ((OUT / "inputs/argument_table.before.rs").read_bytes()
                   if rel.as_posix() == "src/argument_table.rs" else content)
            for digest, data in ((before, old), (after, content)):
                digest.update(rel.as_posix().encode() + b"\0")
                digest.update(len(data).to_bytes(8, "little"))
                digest.update(data)
        build = json.loads((OUT / "build.json").read_text())
        self.assertEqual(before.hexdigest(), build["runtime_source_id_before"])
        self.assertEqual(after.hexdigest(), build["runtime_source_id_after"])
        self.assertNotEqual(before.hexdigest(), after.hexdigest())


if __name__ == "__main__":
    unittest.main(verbosity=2)
