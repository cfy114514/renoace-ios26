from pathlib import Path
from copy import deepcopy
import hashlib
import json
import plistlib
import subprocess
import sys
import tempfile
import unittest
from tools.inventory_renoace_settings import PLAN, inventory, runtime_discovery, validate_plan


ROOT = Path(__file__).resolve().parents[2]
EXTRACT = ROOT / "out/community-pclm10/settings-ios16-inventory/iOSRoot"


def write_plist(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(data))
    return path


def example_plan():
    return {"pages": [{"id": "example", "path": ["Settings", "Example"]}],
            "cases": [{"id": "example.opacity", "page": "example",
                       "preconditions": ["Visible floating button on a fixed background."],
                       "steps": ["Compare idle button at 15% and 100%."],
                       "assertions": ["Only the idle button opacity changes."],
                       "restore": ["Restore opacity and floating button state."],
                       "static_selectors": [{"plist": "Example.bundle/Root.plist",
                                             "match": {"id": "Opacity"}}],
                       "runtime_status": "not-run", "runtime_visible": None}]}


def example_observation():
    return {"schema_version": 1, "pages": [
        {"id": "example", "state": "parent-enabled", "complete": True,
         "evidence": [{"path": "local-device/example.png", "sha256": "a" * 64}],
         "rows": [{"label": "Idle Opacity", "enabled": True,
                   "case_ids": ["example.opacity"]}]}]}


class SettingsInventoryTests(unittest.TestCase):
    def test_real_specifier_shapes_are_not_reported_as_runtime_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = ["System/Library/PreferenceBundles/Example.bundle/Root.plist",
                     "System/Library/PreferenceBundles/Example.bundle/en.lproj/Root.plist",
                     "System/Library/NanoPreferenceBundles/Example.bundle/Root.plist"]
            for name in paths:
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_bytes(plistlib.dumps({"items": [
                    {"cell": "PSGroupCell", "label": "Group"},
                    {"cell": "PSSwitchCell", "label": "Bold", "key": "Bold",
                     "defaults": "com.example.settings"},
                    {"cell": "PSLinkCell", "label": "Details"}]}))
            result = inventory(root)
            self.assertEqual(len(result["cases"]), 2)
            switch, link = result["cases"]
            self.assertEqual(switch["defaults_key"], "Bold")
            self.assertEqual(switch["tests"], [])
            self.assertEqual(link["case_refs"], [])
            self.assertFalse(link["automatic_navigation"])
            self.assertEqual(switch["runtime_status"], "not-run")
            self.assertIsNone(switch["runtime_visible"])
            self.assertNotEqual(switch["id"], link["id"])
            expected_id = hashlib.sha256(f"{paths[0]}:1".encode()).hexdigest()[:16]
            self.assertEqual(switch["id"], "settings-" + expected_id)
            self.assertEqual(inventory(root), result)

    def test_selection_navigation_injection_and_search_index_are_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_plist(root, "Example.bundle/Root.plist", {"items": [
                {"cell": "PSLinkListCell", "detail": "CaptionController", "label": "Captions"},
                {"cell": "PSLinkListCell", "validValues": [0, 1], "validTitles": ["Off", "On"]},
                {"cell": "PSLinkListCell", "valuesDataSource": "runtimeChoices"},
                {"cell": "PSListItemCell", "label": "Left"},
                {"cellClass": "PSListItemCell", "buttonAction": "selectAutomatic:"},
                {"bundle": "DynamicSettings"},
                {"cell": "PSTitleValueCell", "label": "Version"},
                {"cell": "PSSecureEditTextCell", "label": "Password"}]})
            write_plist(root, "Example.bundle/SettingsSearchManifest.plist",
                        {"items": [{"label": "Low Power", "searchURL": "prefs:root=BATTERY"}]})
            result = inventory(root)
            kinds = [c["kind"] for c in result["cases"]]
            self.assertEqual(kinds, ["navigation", "selection-list", "selection-list",
                                    "choice", "choice", "bundle-reference", "read-only",
                                    "secret", "search-index"])
            self.assertTrue(all(c["tests"] == [] for c in result["cases"]))
            self.assertEqual(len(result["partitions"]["discovery_only"]), 2)
            self.assertTrue(any(d["target"] == "CaptionController" for d in result["discovery_candidates"]))

    def test_targeted_binding_preserves_conditions_and_real_slider_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            item = {"cell": "PSSliderCell", "id": "Opacity", "min": 0.15, "max": 1,
                    "default": 0.5, "get": "idleOpacity:", "set": "setIdleOpacity:specifier:",
                    "requiredCapabilities": [{"opaque-key": 1}], "hideWhenDisabled": True,
                    "searchable": False}
            write_plist(root, "System/Example.bundle/Root.plist", {"items": [
                {"cell": "PSGroupCell", "requiredCapabilities": ["ipad"]}, item]})
            result = inventory(root, example_plan())
            row = result["cases"][0]
            self.assertEqual(row["specifier"], item)
            self.assertEqual(row["case_refs"], ["example.opacity"])
            self.assertEqual(row["group_conditions"], {"requiredCapabilities": ["ipad"]})
            self.assertNotIn("searchable", row["conditions"])
            self.assertIsNone(row["defaults_key"])
            self.assertIsNone(row["defaults_domain"])
            self.assertEqual(row["specifier"]["min"], 0.15)
            self.assertEqual(row["tests"], [])
            self.assertEqual(result["counts"]["runtime_passes"], 0)

    def test_sensitive_links_and_switches_do_not_get_navigation_or_mutation_steps(self):
        for label, category in [("APPLE_PAY_CONFIRM_WITH_AST", "payment"),
                                ("Delete All Vocabulary", "destructive"),
                                ("Apple ID", "account"), ("紧急呼叫", "emergency"),
                                ("Set Passcode", "security")]:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                write_plist(root, "Example.bundle/Root.plist", {"items": [
                    {"cell": "PSLinkListCell", "label": label, "detail": "Controller"}]})
                row = inventory(root)["cases"][0]
                self.assertIn(category, row["restrictions"])
                self.assertFalse(row["automatic_navigation"])
                self.assertEqual(row["tests"], [])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_plist(root, "System/Library/PreferenceBundles/SOSSettings.bundle/Root.plist",
                        {"items": [{"cell": "PSSwitchCell", "label": "Enabled"}]})
            self.assertIn("emergency", inventory(root)["cases"][0]["restrictions"])

    def test_localizations_are_evidence_not_duplicate_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_plist(root, "Example.bundle/Root.plist",
                        {"items": [{"cell": "PSSwitchCell", "label": "SWITCH"}]})
            write_plist(root, "Example.bundle/zh_CN.lproj/Root.strings", {"SWITCH": "开关"})
            write_plist(root, "Example.bundle/en.lproj/Root.strings", {"SWITCH": "Switch"})
            result = inventory(root)
            self.assertEqual(len(result["cases"]), 1)
            self.assertEqual({x["value"] for x in result["cases"][0]["localized_labels"]},
                             {"开关", "Switch"})
            self.assertIsNone(result["cases"][0]["runtime_visible"])

    def test_info_only_controller_is_discoverable_without_claiming_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_plist(root, "Applications/Preferences.app/Info.plist",
                        {"NSPrincipalClass": "PreferencesAppController"})
            write_plist(root, "FocusSettings.bundle/Info.plist",
                        {"NSPrincipalClass": "FCUISettingsListController"})
            write_plist(root, "FocusSettings.bundle/Broken.plist", {"ignored": True})
            (root / "FocusSettings.bundle/Broken.plist").write_bytes(b"not a plist")
            result = inventory(root)
            self.assertEqual(result["cases"], [])
            self.assertEqual({x["target"] for x in result["discovery_candidates"]},
                             {"PreferencesAppController", "FCUISettingsListController"})
            self.assertEqual(result["unparsed_files"], ["FocusSettings.bundle/Broken.plist"])

    def test_imported_visibility_never_implies_functional_pass(self):
        result = runtime_discovery(example_observation(), example_plan(), [])
        self.assertTrue(result["rows"][0]["runtime_visible"])
        self.assertEqual(result["rows"][0]["runtime_status"], "not-run")
        self.assertFalse(result["rows"][0]["automatic_navigation"])
        self.assertFalse(result["rows"][0]["review_required"])
        self.assertEqual(result["not_visible"], [])
        self.assertIn("not verified", result["evidence_verification"])

    def test_new_dynamic_pages_and_duplicate_labels_are_preserved(self):
        obs = example_observation()
        obs["pages"][0].update(id="new.dynamic.child", path=["设置", "通知", "测试App"],
                               rows=[{"label": "允许通知"}, {"label": "允许通知"}, {"label": "Apple Pay"}])
        result = runtime_discovery(obs, example_plan(), [])
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(len({r["id"] for r in result["rows"]}), 3)
        self.assertTrue(all(r["review_required"] for r in result["rows"]))
        self.assertIn("payment", result["rows"][2]["restrictions"])
        self.assertEqual(result["pages"][0]["path"], ["设置", "通知", "测试App"])

    def test_absence_is_explicit_state_bound_and_requires_complete_traversal(self):
        obs = example_observation()
        page = obs["pages"][0]
        page["rows"] = []
        self.assertEqual(runtime_discovery(obs, example_plan(), [])["not_visible"], [])
        page["absent_case_ids"] = ["example.opacity"]
        page["complete"] = False
        with self.assertRaisesRegex(ValueError, "complete"):
            runtime_discovery(obs, example_plan(), [])
        page["complete"] = True
        result = runtime_discovery(obs, example_plan(), [])
        self.assertEqual(result["not_visible"][0]["runtime_status"], "not-visible")
        self.assertEqual(result["not_visible"][0]["state"], "parent-enabled")
        other = deepcopy(page)
        other["state"] = "parent-disabled"
        other["absent_case_ids"] = []
        obs["pages"].append(other)
        self.assertEqual(len(runtime_discovery(obs, example_plan(), [])["not_visible"]), 1)

    def test_rejects_unbound_contradictory_or_evidenceless_runtime_records(self):
        mutations = [
            lambda p: p.update(evidence=[]),
            lambda p: p["evidence"][0].update(sha256="not-a-hash"),
            lambda p: p.update(complete="true"),
            lambda p: p.update(absent_case_ids=["example.opacity"]),
            lambda p: p["rows"][0].update(case_ids=["unknown"]),
            lambda p: p["rows"][0].update(candidate_id="unknown"),
            lambda p: p["rows"][0].update(enabled=1),
            lambda p: p.update(path=["Settings", "Another Page"]),
            lambda p: p.update(state=""),
        ]
        for mutation in mutations:
            obs = example_observation()
            mutation(obs["pages"][0])
            with self.subTest(observation=obs), self.assertRaises(ValueError):
                runtime_discovery(obs, example_plan(), [])
        obs = example_observation()
        obs["pages"].append(deepcopy(obs["pages"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            runtime_discovery(obs, example_plan(), [])

    def test_plan_rejects_runtime_claims_missing_assertions_and_external_paths(self):
        for mutation in [
            lambda p: p["cases"][0].update(runtime_status="pass"),
            lambda p: p["cases"][0].update(assertions=[]),
            lambda p: p["cases"][0].update(steps="generic text"),
            lambda p: p["cases"][0].update(page="unknown"),
            lambda p: p["cases"][0].update(static_selectors=["not an object"]),
            lambda p: p["pages"][0].update(resource="../outside.plist"),
            lambda p: p["pages"][0].update(resource="C:/outside.plist"),
            lambda p: p["cases"].append(deepcopy(p["cases"][0])),
            lambda p: p["pages"].append(None),
        ]:
            plan = example_plan()
            mutation(plan)
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                validate_plan(plan)

    def test_invalid_observation_objects_and_cross_page_references_are_rejected(self):
        for page in (None, [], "root"):
            with self.subTest(page=page), self.assertRaises(ValueError):
                runtime_discovery({"schema_version": 1, "pages": [page]}, example_plan(), [])
        plan = example_plan()
        plan["pages"].append({"id": "other", "path": ["Settings", "Other"]})
        obs = example_observation()
        obs["pages"][0]["id"] = "other"
        with self.assertRaisesRegex(ValueError, "another page"):
            runtime_discovery(obs, plan, [])
        for field in ("case_ids", "candidate_id"):
            obs = example_observation()
            obs["pages"][0]["rows"][0][field] = [{}]
            with self.subTest(field=field), self.assertRaises(ValueError):
                runtime_discovery(obs, plan, [])

    def test_reviewed_cases_have_specific_restoration_and_no_recorded_passes(self):
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        validate_plan(plan)
        ids = [c["id"] for c in plan["cases"]]
        self.assertTrue(all(i.startswith("additional.") for i in ids))
        self.assertEqual(len({tuple(c["steps"]) for c in plan["cases"]}), len(ids))
        self.assertEqual(len({tuple(c["restore"]) for c in plan["cases"]}), len(ids))
        for case in plan["cases"]:
            self.assertIn(case["dependency_class"], {"none", "driver", "external-device",
                                                    "fixture", "restricted", "diagnostic"})
            self.assertFalse(case.get("automatic_navigation", False))
        audit = plan["known_regressions"][0]["static_audit"]
        for field in ("iphone_getter", "iphone_setter", "iphone_defaults_domain",
                      "iphone_defaults_key", "iphone_persistence_path"):
            self.assertIsNone(audit[field])
        bold = next(c for c in plan["cases"] if "bold-navigation" in c["id"])
        self.assertEqual(bold["execution_owner"], "primary-agent")
        self.assertEqual(bold["runtime_status"], "not-run")
        self.assertNotIn("static_selectors", bold)

    @unittest.skipUnless(EXTRACT.is_dir(), "extracted iOS resources not available")
    def test_real_resources_preserve_candidate_ids_and_bind_every_reviewed_selector(self):
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        result = inventory(EXTRACT, plan)
        old = json.loads((ROOT / "out/community-pclm10/settings-static-cases.json").read_text(encoding="utf-8"))
        self.assertEqual([c["id"] for c in result["cases"]], [c["id"] for c in old["cases"]])
        self.assertEqual(result["counts"]["static_candidates"], 663)
        self.assertEqual(len(result["sources"]), 102)
        for case in plan["cases"]:
            for selector in case.get("static_selectors", []):
                with self.subTest(case=case["id"], selector=selector):
                    self.assertTrue(any(row["source"].endswith("/" + selector["plist"]) and
                                        all(row["specifier"].get(k) == v for k, v in selector["match"].items())
                                        and case["id"] in row["case_refs"] for row in result["cases"]))
        for page_id in ("root", "notifications", "focus", "screen-time"):
            page = next(p for p in result["pages"] if p["id"] == page_id)
            self.assertTrue(page["resource_found"])
            self.assertEqual(page["static_sources"], [])
            self.assertIsNone(page["runtime_visible"])
        self.assertFalse(any("NanoPreferenceBundles" in c["source"] for c in result["cases"]))
        self.assertEqual(result["counts"]["runtime_passes"], 0)
        json.dumps(result, ensure_ascii=False)

    def test_cli_writes_only_requested_temporary_output_and_rejects_bad_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_plist(root, "extract/System/Example.bundle/Root.plist",
                        {"items": [{"cell": "PSSliderCell", "id": "Opacity"}]})
            plan_path, output = root / "plan.json", root / "output.json"
            plan_path.write_text(json.dumps(example_plan()), encoding="utf-8")
            command = [sys.executable, "-B", str(ROOT / "tools/inventory_renoace_settings.py"),
                       "--root", str(root / "extract"), "--plan", str(plan_path), "--output", str(output)]
            run = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["counts"]["runtime_passes"], 0)
            prior = output.read_bytes()
            bad = root / "bad.json"
            bad.write_text("{}", encoding="utf-8")
            run = subprocess.run(command + ["--observations", str(bad)], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(output.read_bytes(), prior)
