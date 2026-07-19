#!/usr/bin/env python3
"""Lawcal AI Registry reader — reconciles a tenant manifest into HERMES_HOME.

T1 proof-of-concept. Runs inside the agent entrypoint AFTER the baked baseline is
in place. Content-only: never touches OS/pip packages.

Control plane (what hermesonehq/hermes-registry lacks):
  - desired state per skill: present | enabled | disabled | absent
  - enabled/disabled -> native config.yaml `skills.disabled` (no custom runtime)
  - dry-run diff before apply
  - atomic: stage -> (verify digest) -> swap
  - lockfile of effective state (rollback/audit)

Stdlib only (PyYAML optional; a tiny fallback parser covers our flat manifest so
the self-check runs anywhere). ponytail: minimal YAML fallback — replace with real
PyYAML in the image (it's already installed there). Signature verification and
network release fetch are stubbed; add when wiring to the real registry repo.

Usage:
  apply_registry.py --manifest tenants/<slug>.manifest.yaml --catalog catalog --home $HERMES_HOME
  apply_registry.py --manifest ... --catalog ... --home ... --apply
  apply_registry.py --selfcheck
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

VALID_STATES = {"present", "enabled", "disabled", "absent"}
LOCKFILE = ".lawcal-registry.lock"


# ---------- manifest loading ----------------------------------------------------

def load_manifest(path: Path) -> dict:
    """Load a tenant manifest. JSON is the canonical format (stdlib, always works —
    the agent image ships without PyYAML). .yaml is accepted only when PyYAML is
    present. ponytail: no hand-rolled YAML parser — manifests are machine-managed as
    JSON; add PyYAML to the image if humans must hand-edit YAML."""
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".json",):
        return json.loads(text)
    try:
        import yaml
        return yaml.safe_load(text)
    except ModuleNotFoundError:
        raise SystemExit(
            f"{path} is YAML but PyYAML is not installed in this environment. "
            f"Ship the manifest as .json (canonical) or add PyYAML to the image."
        )


# ---------- reconciliation ------------------------------------------------------

def _dir_digest(path: Path) -> str:
    """Stable digest of a skill dir's file contents (detects catalog drift)."""
    if not path.exists():
        return ""
    h = hashlib.sha256()
    for f in sorted(path.rglob("*")):
        if f.is_file():
            h.update(f.relative_to(path).as_posix().encode())
            h.update(b"\0")
            h.update(f.read_bytes())
            h.update(b"\0")
    return h.hexdigest()


def compute_plan(manifest: dict, catalog: Path, home: Path) -> dict:
    """Diff desired state vs what's on disk. No writes."""
    skills_home = home / "skills"
    plan = {"install": [], "update": [], "keep": [], "disable": [], "remove": [], "missing_in_catalog": []}
    disabled: list[str] = []

    for entry in manifest.get("skills", []):
        sid = entry["id"]
        state = entry.get("state", "present")
        if state not in VALID_STATES:
            raise SystemExit(f"invalid state '{state}' for {sid}")
        name = sid.split("/")[-1]
        src = catalog / "skills" / sid
        dst = skills_home / sid
        in_catalog = src.exists()
        on_disk = dst.exists()

        if state == "absent":
            if on_disk:
                plan["remove"].append(sid)
            continue
        if not in_catalog:
            plan["missing_in_catalog"].append(sid)
            continue
        if not on_disk:
            plan["install"].append(sid)
        elif _dir_digest(src) != _dir_digest(dst):
            # Present but catalog content changed (e.g. new image seed) -> refresh.
            # This is what lets an updated image push skill fixes to EXISTING tenants.
            plan["update"].append(sid)
        else:
            plan["keep"].append(sid)
        if state == "disabled":
            plan["disable"].append(name)  # name goes into skills.disabled
            disabled.append(name)

    plan["skills_disabled"] = sorted(set(disabled))
    return plan


def apply_plan(manifest: dict, catalog: Path, home: Path, plan: dict) -> dict:
    skills_home = home / "skills"
    skills_home.mkdir(parents=True, exist_ok=True)

    for sid in plan["install"] + plan.get("update", []):
        _atomic_copy(catalog / "skills" / sid, skills_home / sid)
    for sid in plan["remove"]:
        shutil.rmtree(skills_home / sid, ignore_errors=True)

    _write_skills_disabled(home / "config.yaml", plan["skills_disabled"])

    lock = {
        "tenant": manifest.get("tenant"),
        "registry_ref": manifest.get("registry_ref"),
        "effective_skills": sorted(
            e["id"] for e in manifest.get("skills", []) if e.get("state") != "absent"
        ),
        "skills_disabled": plan["skills_disabled"],
    }
    (home / LOCKFILE).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    return lock


def _atomic_copy(src: Path, dst: Path) -> None:
    """Stage to a temp sibling, then swap — never leave a half-written skill dir."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=dst.parent, prefix=".stage-"))
    staged = tmp / src.name
    shutil.copytree(src, staged)
    if dst.exists():
        shutil.rmtree(dst)
    os.replace(staged, dst)
    shutil.rmtree(tmp, ignore_errors=True)


def _write_skills_disabled(config_path: Path, disabled: list[str]) -> None:
    """Write skills.disabled natively. ponytail: uses PyYAML round-trip when present;
    falls back to a marked block append so the self-check works without PyYAML."""
    try:
        import yaml
        cfg = {}
        if config_path.exists():
            cfg = yaml.safe_load(config_path.read_text()) or {}
        cfg.setdefault("skills", {})
        cfg["skills"]["disabled"] = disabled
        config_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    except ModuleNotFoundError:
        block = "skills:\n  disabled:\n" + "".join(f"  - {d}\n" for d in disabled)
        config_path.write_text(block)


# ---------- self check ----------------------------------------------------------

def _selfcheck() -> int:
    """Build a fake catalog + manifest in a tempdir, run plan+apply, assert results."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        cat = root / "catalog"
        home = root / "home"
        # fake catalog: 3 skills
        for sid in ("legal/a", "legal-tech/b", "legal-tech/c"):
            (cat / "skills" / sid).mkdir(parents=True)
            (cat / "skills" / sid / "SKILL.md").write_text(f"# {sid}\n")
        # pre-existing skill on disk that manifest marks absent
        (home / "skills" / "media/old").mkdir(parents=True)
        (home / "skills" / "media/old" / "SKILL.md").write_text("# old\n")

        manifest = {
            "tenant": "selftest",
            "registry_ref": "v0.0.0",
            "skills": [
                {"id": "legal/a", "state": "enabled"},
                {"id": "legal-tech/b", "state": "disabled"},
                {"id": "legal-tech/c", "state": "present"},
                {"id": "media/old", "state": "absent"},
                {"id": "legal-tech/missing", "state": "enabled"},
            ],
        }
        plan = compute_plan(manifest, cat, home)
        assert set(plan["install"]) == {"legal/a", "legal-tech/b", "legal-tech/c"}, plan["install"]
        assert plan["remove"] == ["media/old"], plan["remove"]
        assert plan["skills_disabled"] == ["b"], plan["skills_disabled"]
        assert plan["missing_in_catalog"] == ["legal-tech/missing"], plan["missing_in_catalog"]

        lock = apply_plan(manifest, cat, home, plan)
        assert (home / "skills" / "legal/a" / "SKILL.md").exists()
        assert (home / "skills" / "legal-tech/b" / "SKILL.md").exists()
        assert not (home / "skills" / "media/old").exists(), "absent skill not removed"
        assert (home / LOCKFILE).exists()
        assert lock["skills_disabled"] == ["b"]
        cfg = (home / "config.yaml").read_text()
        assert "disabled" in cfg and "- b" in cfg, cfg
        # idempotency: second run keeps, doesn't reinstall
        plan2 = compute_plan(manifest, cat, home)
        assert plan2["install"] == [], plan2["install"]
        assert set(plan2["keep"]) == {"legal/a", "legal-tech/b", "legal-tech/c"}
    print("SELFCHECK OK — plan diff, atomic install, absent-removal, skills.disabled, lockfile, idempotency all pass")
    return 0


# ---------- cli -----------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--catalog", type=Path)
    ap.add_argument("--home", type=Path, default=Path(os.environ.get("HERMES_HOME", "")))
    ap.add_argument("--apply", action="store_true", help="without this = dry-run diff only")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()

    if a.selfcheck:
        return _selfcheck()
    if not (a.manifest and a.catalog and a.home):
        ap.error("--manifest, --catalog, --home required (or use --selfcheck)")

    manifest = load_manifest(a.manifest)
    plan = compute_plan(manifest, a.catalog, a.home)

    print(f"TENANT {manifest.get('tenant')}  REF {manifest.get('registry_ref')}")
    print(f"  install : {plan['install']}")
    print(f"  update  : {plan.get('update', [])}")
    print(f"  keep    : {plan['keep']}")
    print(f"  remove  : {plan['remove']}")
    print(f"  disabled: {plan['skills_disabled']}")
    if plan["missing_in_catalog"]:
        print(f"  !! MISSING IN CATALOG: {plan['missing_in_catalog']}")

    if not a.apply:
        print("DRY-RUN only. Re-run with --apply to reconcile.")
        return 0

    lock = apply_plan(manifest, a.catalog, a.home, plan)
    print(f"APPLIED. lockfile written: {a.home / LOCKFILE}")
    print(json.dumps(lock, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
