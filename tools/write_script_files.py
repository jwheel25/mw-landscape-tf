#!/usr/bin/env python3
"""Write or overwrite one scripts/<category>/<stem>.sh + .meta.yaml (and
optionally an attachment file next to it) from GitHub Actions
workflow_dispatch inputs — see .github/workflows/create-script.yml.

Usage: python3 tools/write_script_files.py <category> <stem>

The script body comes from CODE (pasted directly into the form), or
CODE_FILE (a path the workflow downloaded CODE_URL into), or — if neither
is set — whatever's already at scripts/<category>/<stem>.sh, because the
user uploaded the real .sh file straight to this branch via GitHub's own
browser upload before running the workflow (see create-script.yml for the
three ways in). The attachment works the same way, except there's no
"paste" option for it (it's binary): ATTACHMENT_FILE_NAME plus
ATTACHMENT_CONTENT_FILE (downloaded from attachment_url) writes a fetched
attachment; with neither set, an attachment the user already uploaded
directly is left alone and still gets caught by validate_scripts.py if its
name doesn't match the convention.
"""
import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from write_profile_yaml import validate_filename_stem  # reuse the Windows-filename guard

CATEGORIES = {"enrollment", "install", "uninstall", "config", "maintenance"}


def require(env: dict, key: str, path) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise SystemExit(f"ERROR: {key} is required to write {path}")
    return value


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in CATEGORIES:
        raise SystemExit(
            f"usage: write_script_files.py {{{','.join(sorted(CATEGORIES))}}} <file-stem>"
        )
    category, stem = sys.argv[1], sys.argv[2]
    validate_filename_stem(stem)
    if not stem.startswith(f"{category}-"):
        raise SystemExit(
            f"ERROR: file_name {stem!r} must start with '{category}-' to match "
            f"its category folder (see scripts/README.md)."
        )

    env = os.environ
    script_dir = Path("scripts") / category
    script_dir.mkdir(parents=True, exist_ok=True)
    script_path = script_dir / f"{stem}.sh"
    meta_path = script_dir / f"{stem}.meta.yaml"

    code = env.get("CODE", "").strip()
    code_file = env.get("CODE_FILE", "").strip()
    if code:
        pass
    elif code_file:
        code = Path(code_file).read_text()
    elif script_path.exists():
        code = script_path.read_text()
    else:
        raise SystemExit(
            f"ERROR: no script body given for {script_path} — paste it into "
            f"code, set code_url, or upload the .sh file directly to this "
            f"branch before running this workflow."
        )
    if not code.startswith("#!"):
        raise SystemExit(
            f"ERROR: script body must start with a shebang line (e.g. "
            f"'#!/bin/bash') ({script_path})"
        )
    if not code.endswith("\n"):
        code += "\n"
    script_path.write_text(code)

    meta = {
        "title": require(env, "TITLE", meta_path),
        "description": require(env, "DESCRIPTION", meta_path),
        "time_limit": int(require(env, "TIME_LIMIT", meta_path)),
        # SCRIPT_USERNAME, not USERNAME -- that name is special-cased by some
        # shells/OS login machinery and can get silently overridden.
        "username": require(env, "SCRIPT_USERNAME", meta_path),
        "enabled": env.get("ENABLED", "true").lower() != "false",
    }
    if env.get("ACCESS_GROUP", "").strip():
        meta["access_group"] = env["ACCESS_GROUP"].strip()
    meta_path.write_text(yaml.safe_dump(meta, sort_keys=False))
    print(f"wrote {script_path}")
    print(f"wrote {meta_path}")

    attachment_file_name = env.get("ATTACHMENT_FILE_NAME", "").strip()
    attachment_content_file = env.get("ATTACHMENT_CONTENT_FILE", "").strip()
    if attachment_file_name and attachment_content_file:
        if not attachment_file_name.startswith(f"{stem}."):
            raise SystemExit(
                f"ERROR: attachment_file_name {attachment_file_name!r} must start "
                f"with '{stem}.' so validate_scripts.py recognizes it as this "
                f"script's attachment."
            )
        attachment_path = script_dir / attachment_file_name
        attachment_path.write_bytes(Path(attachment_content_file).read_bytes())
        print(f"wrote {attachment_path}")
    # else: no attachment, or the user already uploaded one directly to this
    # branch -- left as-is; validate_scripts.py still checks its naming.

    return 0


if __name__ == "__main__":
    sys.exit(main())
