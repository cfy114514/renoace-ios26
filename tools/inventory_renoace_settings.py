#!/usr/bin/env python3
"""Inventory Settings candidates and bind reviewed cases; never operate a device."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import plistlib
import re


PLAN = Path(__file__).resolve().parents[1] / "device/renoace/settings-additional-cases.json"
GROUPS = {"PSGroupCell", "PSSpacerCell", "PSGroupSpecifier"}
CONTROLS = {
    "PSSwitchCell": "toggle", "PSToggleSwitchSpecifier": "toggle",
    "PSSliderCell": "slider", "PSSliderSpecifier": "slider",
    "PSListItemCell": "choice", "PSSegmentCell": "choice",
    "PSEditTextCell": "text", "PSTextFieldSpecifier": "text",
    "PSSecureEditTextCell": "secret", "PSTitleValueCell": "read-only",
    "PSButtonCell": "action",
}


def identity(prefix, value):
    return prefix + hashlib.sha256(value.encode()).hexdigest()[:16]


def excluded(path):
    return "NanoPreferenceBundles" in path.parts or "simulator" in path.name.lower()


def control_kind(item, search_manifest=False):
    cell = item.get("cell", item.get("Type", item.get("cellClass")))
    if search_manifest or "searchURL" in item:
        return "search-index"
    if not cell and "bundle" in item:
        return "bundle-reference"
    if cell in GROUPS:
        return "group"
    if cell in ("PSLinkCell", "PSLinkListCell", "PSMultiValueSpecifier"):
        if any(key in item for key in ("validValues", "Values", "valuesDataSource")):
            return "selection-list"
        return "navigation" if item.get("detail") or item.get("bundle") else "dynamic-link"
    return CONTROLS.get(cell, "custom")


def restrictions(source, item):
    # Conservative triage only: an unflagged row is never permission to tap it.
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", source.lower() + json.dumps(
        {k: item[k] for k in ("id", "key", "label", "Title", "buttonAction",
                              "confirmationAction", "detail", "pane") if k in item},
        ensure_ascii=False).lower())
    reasons = []
    categories = {
        "account": ("accountsettings", "appleid", "icloud", "signin", "signout", "backupenabled", "账户", "账号"),
        "payment": ("applepay", "payment", "purchase", "creditcard", "wallet", "付款", "支付", "购买"),
        "emergency": ("sossettings", "emergency", "紧急", "急救"),
        "destructive": ("erase", "reset", "delete", "removeall", "抹除", "还原", "重置", "删除"),
        "security": ("password", "passcode", "setpin", "pinsheet", "devicepin", "密码"),
    }
    for reason, words in categories.items():
        if any(word in text for word in words):
            reasons.append(reason)
    if item.get("isDestructive") and "destructive" not in reasons:
        reasons.append("destructive")
    if "confirmation" in item:
        reasons.append("confirmation")
    return reasons


def conditions(item):
    return {k: v for k, v in item.items() if k.startswith(
        ("required", "requires", "hideWhen", "musicRequired", "musicDynamic", "safari"))
        or k in ("enabled", "inBuddySetup", "shouldShowSelector")}


def validate_plan(plan):
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    for collection in ("pages", "cases"):
        if not isinstance(plan.get(collection, []), list):
            raise ValueError(f"{collection} must be a list")
        entries = plan.get(collection, [])
        if any(not isinstance(entry, dict) for entry in entries):
            raise ValueError(f"{collection} entries must be objects")
        ids = [entry.get("id") for entry in entries]
        if any(not isinstance(value, str) or not value.strip() for value in ids):
            raise ValueError(f"{collection} IDs must be nonempty strings")
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate {collection} ID")
    for page in plan.get("pages", []):
        if not isinstance(page.get("path"), list) or not page["path"] or any(
                not isinstance(part, str) or not part.strip() for part in page["path"]):
            raise ValueError("page requires a nonempty path of labels")
        resource = page.get("resource")
        if resource is not None and (not isinstance(resource, str) or
                "\\" in resource or ":" in resource or resource.startswith("/") or
                ".." in resource.split("/")):
            raise ValueError("resource must be a relative path within the extracted root")
    pages = {p["id"] for p in plan.get("pages", [])}
    for case in plan.get("cases", []):
        if not isinstance(case.get("page"), str) or case["page"] not in pages:
            raise ValueError(f"unknown page in {case['id']}")
        for field in ("preconditions", "steps", "assertions", "restore"):
            value = case.get(field)
            if not isinstance(value, list) or not value or any(
                    not isinstance(step, str) or not step.strip() for step in value):
                raise ValueError(f"{case['id']}: {field} must be a nonempty list of instructions")
        if case.get("runtime_status") != "not-run" or case.get("runtime_visible") is not None:
            raise ValueError(f"{case['id']}: reviewed plan must not contain runtime results")
        selectors = case.get("static_selectors", [])
        if not isinstance(selectors, list):
            raise ValueError("static_selectors must be a list")
        for selector in selectors:
            if not isinstance(selector, dict) or not isinstance(selector.get("plist"), str) or not selector["plist"] or not isinstance(
                    selector.get("match"), dict) or not selector["match"]:
                raise ValueError("static selectors need a plist suffix and a nonempty match")


def runtime_discovery(observations, plan, candidates):
    """Read an operator's exported observations, not a live UI or a pass/fail result."""
    if not isinstance(observations, dict) or observations.get("schema_version") != 1 or not isinstance(
            observations.get("pages"), list):
        raise ValueError("observations require schema_version=1 and pages")
    cases = {c["id"]: c for c in plan.get("cases", [])}
    pages = {p["id"]: p for p in plan.get("pages", [])}
    candidate_ids = {c["id"] for c in candidates}
    seen, rows, absent, discovered_pages = set(), [], [], []
    for page in observations["pages"]:
        if not isinstance(page, dict):
            raise ValueError("observed page must be an object")
        page_id, state = page.get("id"), page.get("state")
        if not isinstance(page_id, str) or not page_id.strip() or not isinstance(state, str) or not state.strip():
            raise ValueError("observation needs a page ID and a nonempty state")
        path = page.get("path", pages.get(page_id, {}).get("path"))
        if not isinstance(path, list) or not path or any(
                not isinstance(part, str) or not part.strip() for part in path):
            raise ValueError("a newly discovered page needs its full path")
        if page_id in pages and pages[page_id]["path"] != path:
            raise ValueError("page ID reused for a different path")
        pages.setdefault(page_id, {"path": path})
        if (page_id, state) in seen:
            raise ValueError("duplicate page/state observation; combine scroll segments first")
        seen.add((page_id, state))
        if not isinstance(page.get("complete"), bool):
            raise ValueError("page.complete must be boolean")
        evidence = page.get("evidence")
        if not isinstance(evidence, list) or not evidence or any(
                not isinstance(e, dict) or not isinstance(e.get("path"), str) or not e["path"].strip()
                or not re.fullmatch(r"[0-9a-fA-F]{64}", str(e.get("sha256", ""))) for e in evidence):
            raise ValueError("page evidence requires paths and SHA-256 references")
        if not isinstance(page.get("rows"), list):
            raise ValueError("page.rows must be a list")
        discovered_pages.append({"id": page_id, "path": path, "state": state,
                                 "complete": page["complete"], "evidence": evidence})
        present = set()
        for index, row in enumerate(page["rows"]):
            if not isinstance(row, dict) or not isinstance(row.get("label"), str) or not row["label"].strip():
                raise ValueError("runtime row requires a nonempty label")
            refs = row.get("case_ids", [])
            if not isinstance(refs, list) or any(
                    not isinstance(ref, str) or ref not in cases or cases[ref]["page"] != page_id for ref in refs):
                raise ValueError("runtime case reference is unknown or belongs to another page")
            candidate = row.get("candidate_id")
            if candidate is not None and (not isinstance(candidate, str) or candidate not in candidate_ids):
                raise ValueError("unknown static candidate ID")
            if row.get("enabled") is not None and not isinstance(row["enabled"], bool):
                raise ValueError("runtime enabled must be boolean or null")
            present.update(refs)
            rows.append({
                "id": identity("runtime-", f"{page_id}:{state}:{index}"),
                "page": page_id, "path": path, "state": state, "label": row["label"],
                "control": row.get("control", "unknown"), "enabled": row.get("enabled"),
                "candidate_id": candidate, "case_ids": refs,
                "review_required": not refs,
                "restrictions": restrictions("/".join(pages[page_id]["path"]), row),
                "automatic_navigation": False, "runtime_visible": True,
                "runtime_status": "not-run", "evidence": evidence,
            })
        missing = page.get("absent_case_ids", [])
        if not isinstance(missing, list) or (missing and not page["complete"]):
            raise ValueError("absence requires a complete page traversal")
        for ref in missing:
            if not isinstance(ref, str) or ref not in cases or cases[ref]["page"] != page_id or ref in present:
                raise ValueError("invalid or contradictory absence")
            absent.append({"case_id": ref, "page": page_id, "state": state,
                           "runtime_status": "not-visible", "evidence": evidence})
    return {"pages": discovered_pages, "rows": rows, "not_visible": absent,
            "evidence_verification": "Imported references only; files and physical effects were not verified.",
            "absence_policy": "No absence inferred from an omitted row, an unvisited page or a different state."}


def inventory(root, plan=None, observations=None):
    root = Path(root)
    plan = {} if plan is None else plan
    validate_plan(plan)
    cases, sources, bundles, rejected, discovery, string_sources = [], [], [], [], [], []
    localizations = {}
    for path in sorted(root.rglob("*.strings")):
        if excluded(path):
            continue
        relative = path.relative_to(root).as_posix()
        string_sources.append(relative)
        if path.parent.name not in ("en.lproj", "English.lproj", "zh_CN.lproj", "zh-Hans.lproj"):
            continue
        try:
            table = plistlib.loads(path.read_bytes())
        except (ValueError, plistlib.InvalidFileException):
            rejected.append(relative)
            continue
        if isinstance(table, dict):
            for key, value in table.items():
                if isinstance(value, str):
                    localizations.setdefault((path.parent.parent, key), []).append(
                        {"source": relative, "value": value})
    for path in sorted(root.rglob("*.plist")):
        relative = path.relative_to(root).as_posix()
        if excluded(path) or any(p.endswith(".lproj") for p in path.parts):
            continue
        raw = path.read_bytes()
        try:
            data = plistlib.loads(raw)
        except (ValueError, plistlib.InvalidFileException):
            rejected.append(relative)
            continue
        if not isinstance(data, dict):
            continue
        sha = hashlib.sha256(raw).hexdigest()
        if path.name == "Info.plist" and path.parent.suffix in (".bundle", ".app"):
            bundles.append({"path": relative, "identifier": data.get("CFBundleIdentifier"),
                            "principal_class": data.get("NSPrincipalClass"),
                            "search_controller": data.get("PSSearchControllerClass")})
            for key in ("NSPrincipalClass", "PSSearchControllerClass"):
                if data.get(key):
                    discovery.append({"source": relative, "source_sha256": sha,
                                      "kind": key, "target": data[key], "runtime_visible": None})
        specifiers = data.get("items", data.get("PreferenceSpecifiers"))
        if not isinstance(specifiers, list):
            continue
        sources.append({"path": relative, "sha256": sha, "rows": len(specifiers)})
        group = {}
        for index, item in enumerate(specifiers):
            if not isinstance(item, dict):
                continue
            kind = control_kind(item, path.name == "SettingsSearchManifest.plist")
            if kind == "group":
                group = item
                continue
            label = str(next((item[k] for k in ("label", "Title", "id", "key", "Key")
                              if item.get(k) is not None), f"row-{index}"))
            refs = [case["id"] for case in plan.get("cases", [])
                    if any(relative.endswith("/" + selector["plist"]) and
                           all(item.get(k) == v for k, v in selector["match"].items())
                           for selector in case.get("static_selectors", []))]
            reasons = restrictions(relative, item)
            cases.append({"id": identity("settings-", f"{relative}:{index}"), "source": relative,
                          "source_sha256": sha, "row": index,
                          "cell": item.get("cell", item.get("Type", item.get("cellClass", "dynamic"))),
                          "kind": kind, "label": label,
                          "localized_labels": localizations.get((path.parent, label), []),
                          "specifier_id": item.get("id"), "defaults_domain": item.get("defaults"),
                          "defaults_key": item.get("key", item.get("Key")),
                          "specifier": item, "conditions": conditions(item),
                          "page_conditions": conditions(data), "group_conditions": conditions(group),
                          "restrictions": reasons, "automatic_navigation": False,
                          "case_refs": refs, "tests": [], "runtime_status": "not-run",
                          "runtime_visible": None, "evidence": []})
            for key in ("detail", "bundle", "searchPlist", "searchURL"):
                if item.get(key) and item[key] != "nil":
                    discovery.append({"source": relative, "source_sha256": sha, "row": index,
                                      "kind": key, "target": item[key], "runtime_visible": None})
    pages = []
    for page in plan.get("pages", []):
        anchors = [s for s in sources if any(s["path"].endswith("/" + p)
                                            for p in page.get("static_plists", []))]
        resource = page.get("resource")
        resource_path = root / resource if resource else None
        pages.append({**page, "static_sources": [s["path"] for s in anchors],
                      "resource_found": resource_path.is_file() if resource_path else False,
                      "resource_sha256": hashlib.sha256(resource_path.read_bytes()).hexdigest()
                      if resource_path and resource_path.is_file() else None,
                      "runtime_visible": None, "runtime_status": "not-run"})
    result = {"schema_version": 2,
            "scope": "Static candidates and controller/search references are not visible rows or executed tests.",
            "watch_and_simulator_rows_excluded": True, "localizations_deduplicated": True,
            "sources": sources, "bundles": bundles, "unparsed_files": rejected, "cases": cases,
            "string_sources": string_sources, "pages": pages, "discovery_candidates": discovery,
            "functional_cases": plan.get("cases", []),
            "known_regressions": plan.get("known_regressions", []),
            "partitions": {
                "restricted": [c["id"] for c in cases if c["restrictions"]],
                "conditional": [c["id"] for c in cases if c["conditions"] or
                                c["page_conditions"] or c["group_conditions"]],
                "discovery_only": [c["id"] for c in cases if c["kind"] in ("search-index", "bundle-reference")],
                "needs_case_design": [c["id"] for c in cases if not c["case_refs"]],
                "external_device_cases": [c["id"] for c in plan.get("cases", [])
                                          if c.get("dependency_class") == "external-device"],
                "driver_dependent_cases": [c["id"] for c in plan.get("cases", [])
                                           if c.get("dependency_class") == "driver"],
            },
            "counts": {"static_candidates": len(cases), "kinds": dict(Counter(c["kind"] for c in cases)),
                       "targeted_candidates": sum(bool(c["case_refs"]) for c in cases),
                       "functional_cases": len(plan.get("cases", [])), "runtime_passes": 0}}
    result["runtime_discovery"] = runtime_discovery(observations, plan, cases) if observations is not None else {
        "rows": [], "not_visible": [], "status": "no-observations"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--observations", type=Path, help="Offline exported page observations; never read a device")
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("extracted system root is absent")
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        observations = json.loads(args.observations.read_text(encoding="utf-8")) if args.observations else None
        result = inventory(args.root, plan, observations)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    if not result["cases"]:
        parser.error("no specifiers found; inventory is not accepted")
    ids = [case["id"] for case in result["cases"]]
    assert len(set(ids)) == len(ids)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SETTINGS_CANDIDATES_GENERATED", len(ids), "sources", len(result["sources"]),
          "functional_cases", len(result["functional_cases"]), "runtime_passes", 0)


if __name__ == "__main__":
    main()
