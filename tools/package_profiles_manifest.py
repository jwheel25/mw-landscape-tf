#!/usr/bin/env python3
"""Generate terraform/.generated/package_profiles.json from
package-profiles/ for Terraform to consume via jsondecode(file(...)) —
see terraform/package_profiles.tf.

Run from the repo root: python3 tools/package_profiles_manifest.py

Like upgrade-profiles/ (tools/upgrade_profiles_manifest.py), carries no
secrets, so nothing here needs to stay out of git — this exists only to
apply the same per-environment title prefix as scripts, so development's
and test's package profiles can't collide on title with production's or
each other's in the shared Landscape account.
"""
import json
import os
import sys
from pathlib import Path

import yaml

PROFILES_DIR = Path(__file__).resolve().parent.parent / "package-profiles"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "terraform" / ".generated" / "package_profiles.json"

REQUIRED_FIELDS = ("title", "description")

DEFAULTS = {
    "access_group": "global",
    "constraints": [],
    "all_computers": False,
    "tags": [],
}


def load_profiles():
    for profile_path in sorted(PROFILES_DIR.glob("*.yaml")):
        meta = yaml.safe_load(profile_path.read_text()) or {}
        if not meta.get("enabled", True):
            continue
        for key in REQUIRED_FIELDS:
            if key not in meta:
                raise SystemExit(f"ERROR: {profile_path} is missing required field {key!r}")
        yield meta


def build_profile_entry(meta: dict, title_prefix: str) -> dict:
    entry = {**DEFAULTS, **meta}
    entry["title"] = title_prefix + meta["title"]
    entry.pop("enabled", None)
    return entry


def main() -> int:
    title_prefix = os.environ.get("SCRIPT_TITLE_PREFIX", "")

    profiles = [build_profile_entry(meta, title_prefix) for meta in load_profiles()]

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps({"profiles": profiles}, indent=2))
    print(f"wrote {OUTPUT_PATH} ({len(profiles)} package profile(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
