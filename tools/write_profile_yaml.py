#!/usr/bin/env python3
"""Write or overwrite one reboot-profiles/*.yaml or upgrade-profiles/*.yaml
file from GitHub Actions workflow_dispatch inputs — see
.github/workflows/create-reboot-profile.yml and
.github/workflows/create-upgrade-profile.yml. Lets a profile be created or
edited by filling in a form instead of hand-editing YAML; editing means
re-running the workflow with the same file stem and the full set of desired
fields, since this always writes the complete file rather than patching it.

Usage: python3 tools/write_profile_yaml.py reboot|upgrade <file-stem>
Reads every field as its own environment variable, named after the
workflow_dispatch input (see those two workflow files for the exact list).
"""
import os
import re
import sys
from pathlib import Path

import yaml

# deploy-*.yml / reconcile-*.yml run on a self-hosted *Windows* runner, which
# can't even check out a repo containing a filename with these characters —
# actions/checkout's archive extraction fails outright ("Expected exactly
# one directory inside archive") for the whole repo, not just this file, so
# this is checked here rather than left for CI to catch later. The
# create-*-profile.yml workflows themselves run on ubuntu-latest, where such
# a filename writes and commits just fine, which is why this slipped through
# once already (see the "Upgrade all | TEST" incident) — this isn't a
# platform-specific OS check so much as "safe everywhere the repo is
# checked out," which must include Windows.
_WINDOWS_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def validate_filename_stem(stem: str) -> None:
    if _WINDOWS_ILLEGAL_CHARS.search(stem):
        raise SystemExit(
            f"ERROR: file_name {stem!r} contains a character that's illegal in a "
            'Windows filename (< > : " / \\ | ? * or a control character) — the '
            "deploy/reconcile workflows run on a self-hosted Windows runner and "
            "can't check out a repo containing such a file. Pick a different file_name."
        )
    if stem.rstrip() != stem or stem.rstrip(".") != stem:
        raise SystemExit(
            f"ERROR: file_name {stem!r} has a trailing space or dot, which Windows "
            "silently strips from filenames — pick a different file_name."
        )
    if stem.split(".")[0].upper() in _WINDOWS_RESERVED_NAMES:
        raise SystemExit(
            f"ERROR: file_name {stem!r} is a reserved Windows device name — pick a "
            "different file_name."
        )


DIRS = {
    "reboot": "reboot-profiles",
    "upgrade": "upgrade-profiles",
    "wsl": "wsl-profiles",
    "removal": "removal-profiles",
    "package": "package-profiles",
    "usg": "usg-profiles",
}


def split_list(value: str) -> list:
    return [v.strip() for v in value.split(",") if v.strip()]


def require(env: dict, key: str, path) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise SystemExit(f"ERROR: {key} is required to write {path}")
    return value


def build_reboot_profile(env: dict, path) -> dict:
    profile = {
        "title": require(env, "TITLE", path),
        "on_days": split_list(require(env, "ON_DAYS", path)),
        "at_hour": int(require(env, "AT_HOUR", path)),
    }
    if env.get("AT_MINUTE", "").strip():
        profile["at_minute"] = int(env["AT_MINUTE"])
    if env.get("ALL_COMPUTERS", "").lower() == "true":
        profile["all_computers"] = True
    if env.get("DELIVER_WITHIN", "").strip():
        profile["deliver_within"] = int(env["DELIVER_WITHIN"])
    if env.get("DELIVER_DELAY_WINDOW", "").strip():
        profile["deliver_delay_window"] = int(env["DELIVER_DELAY_WINDOW"])
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("TAGS", "").strip():
        profile["tags"] = split_list(env["TAGS"])
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


def build_upgrade_profile(env: dict, path) -> dict:
    every = require(env, "EVERY", path)
    profile = {
        "title": require(env, "TITLE", path),
        "every": every,
        "at_hour": int(require(env, "AT_HOUR", path)),
        "upgrade_type": require(env, "UPGRADE_TYPE", path),
    }
    on_days = split_list(env.get("ON_DAYS", ""))
    if every == "week" and not on_days:
        raise SystemExit(f"ERROR: on_days is required when every=week ({path})")
    if on_days:
        profile["on_days"] = on_days
    if env.get("AT_MINUTE", "").strip():
        profile["at_minute"] = int(env["AT_MINUTE"])
    if env.get("DELIVER_WITHIN", "").strip():
        profile["deliver_within"] = int(env["DELIVER_WITHIN"])
    if env.get("DELIVER_DELAY_WINDOW", "").strip():
        profile["deliver_delay_window"] = int(env["DELIVER_DELAY_WINDOW"])
    if env.get("AUTOREMOVE", "").lower() == "true":
        profile["autoremove"] = True
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("ALL_COMPUTERS", "").lower() == "true":
        profile["all_computers"] = True
    if env.get("TAGS", "").strip():
        profile["tags"] = split_list(env["TAGS"])
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


def build_wsl_profile(env: dict, path) -> dict:
    profile = {
        "title": require(env, "TITLE", path),
        "description": require(env, "DESCRIPTION", path),
        "image_name": require(env, "IMAGE_NAME", path),
    }
    if env.get("IMAGE_SOURCE", "").strip():
        profile["image_source"] = env["IMAGE_SOURCE"].strip()
    if env.get("CLOUD_INIT_CONTENTS", "").strip():
        profile["cloud_init_contents"] = env["CLOUD_INIT_CONTENTS"].strip()
    if env.get("ONLY_LANDSCAPE_CREATED", "").lower() == "true":
        profile["only_landscape_created"] = True
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("ALL_COMPUTERS", "").lower() == "true":
        profile["all_computers"] = True
    if env.get("TAGS", "").strip():
        profile["tags"] = split_list(env["TAGS"])
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


def build_removal_profile(env: dict, path) -> dict:
    profile = {
        "title": require(env, "TITLE", path),
        "days_without_exchange": int(require(env, "DAYS_WITHOUT_EXCHANGE", path)),
    }
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


def build_package_profile(env: dict, path) -> dict:
    profile = {
        "title": require(env, "TITLE", path),
        "description": require(env, "DESCRIPTION", path),
    }
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("CONSTRAINTS", "").strip():
        profile["constraints"] = split_list(env["CONSTRAINTS"])
    if env.get("ALL_COMPUTERS", "").lower() == "true":
        profile["all_computers"] = True
    if env.get("TAGS", "").strip():
        profile["tags"] = split_list(env["TAGS"])
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


def build_usg_profile(env: dict, path) -> dict:
    profile = {
        "title": require(env, "TITLE", path),
        "benchmark": require(env, "BENCHMARK", path),
        "mode": require(env, "MODE", path),
        "schedule": require(env, "SCHEDULE", path),
        "start_date": require(env, "START_DATE", path),
    }
    if env.get("ACCESS_GROUP", "").strip():
        profile["access_group"] = env["ACCESS_GROUP"].strip()
    if env.get("ALL_COMPUTERS", "").lower() == "true":
        profile["all_computers"] = True
    if env.get("TAGS", "").strip():
        profile["tags"] = split_list(env["TAGS"])
    if env.get("RESTART_DELIVER_DELAY", "").strip():
        profile["restart_deliver_delay"] = int(env["RESTART_DELIVER_DELAY"])
    if env.get("RESTART_DELIVER_DELAY_WINDOW", "").strip():
        profile["restart_deliver_delay_window"] = int(env["RESTART_DELIVER_DELAY_WINDOW"])
    if env.get("TAILORING_FILE", "").strip():
        profile["tailoring_file"] = env["TAILORING_FILE"]
    if env.get("ENABLED", "true").lower() == "false":
        profile["enabled"] = False
    return profile


BUILDERS = {
    "reboot": build_reboot_profile,
    "upgrade": build_upgrade_profile,
    "wsl": build_wsl_profile,
    "removal": build_removal_profile,
    "package": build_package_profile,
    "usg": build_usg_profile,
}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in DIRS:
        raise SystemExit("usage: write_profile_yaml.py reboot|upgrade <file-stem>")
    kind, stem = sys.argv[1], sys.argv[2]
    validate_filename_stem(stem)
    path = Path(DIRS[kind]) / f"{stem}.yaml"

    profile = BUILDERS[kind](os.environ, path)

    path.write_text(yaml.safe_dump(profile, sort_keys=False))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
