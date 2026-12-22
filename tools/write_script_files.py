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

If the uploaded file(s) don't already match the <stem>.sh / <stem>.<ext>
convention -- e.g. someone uploaded "chrome-install.sh" while creating
"install-chrome" -- find_unclaimed_files() picks out whichever file(s) in
that category folder aren't claimed by any existing script (by name) and
auto-renames one that looks like a script (starts with a shebang) to
<stem>.sh, and/or one that doesn't to <stem><original-extension>, rather
than erroring over a naming mismatch the user has no reason to know about
up front. More than one unclaimed candidate on either side is ambiguous
and still an error.
"""
import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from write_profile_yaml import validate_filename_stem  # reuse the Windows-filename guard

CATEGORIES = {"enrollment", "install", "uninstall", "config", "maintenance"}

IGNORED_NAMES = {"README.md"}


def require(env: dict, key: str, path) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise SystemExit(f"ERROR: {key} is required to write {path}")
    return value


def find_unclaimed_files(script_dir: Path, stem: str) -> "list[Path]":
    """Files in script_dir not already named for this stem or any other
    script's *.meta.yaml sidecar -- candidates for a just-uploaded file
    that needs renaming to match the convention."""
    if not script_dir.is_dir():
        return []
    owned_stems = {stem} | {
        p.name[: -len(".meta.yaml")] for p in script_dir.glob("*.meta.yaml")
    }
    unclaimed = []
    for entry in sorted(script_dir.iterdir()):
        if entry.is_dir() or entry.name in IGNORED_NAMES or entry.name.endswith(".meta.yaml"):
            continue
        if any(entry.name.startswith(f"{owned}.") for owned in owned_stems):
            continue
        unclaimed.append(entry)
    return unclaimed


def looks_like_script(path: Path) -> bool:
    try:
        return path.open("rb").read(2) == b"#!"
    except OSError:
        return False


_KNOWN_MULTI_PART_EXTENSIONS = (".tar.gz", ".tar.bz2", ".tar.xz")


def guess_extension(name: str) -> str:
    """name.suffix, except for recognized multi-part extensions like
    .tar.gz -- Path.suffixes would also sweep in any other dots in the
    name (e.g. "setup.v2.tar.gz"), which isn't what we want here."""
    lower = name.lower()
    for multi in _KNOWN_MULTI_PART_EXTENSIONS:
        if lower.endswith(multi):
            return name[-len(multi) :]
    return Path(name).suffix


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
        script_candidates = [p for p in find_unclaimed_files(script_dir, stem) if looks_like_script(p)]
        if len(script_candidates) > 1:
            raise SystemExit(
                f"ERROR: found multiple uploaded files in {script_dir} that look like "
                f"a script (start with a shebang), not sure which is for {stem}: "
                f"{', '.join(p.name for p in script_candidates)}. Remove the extras, "
                f"or rename the right one to '{stem}.sh' yourself."
            )
        if not script_candidates:
            raise SystemExit(
                f"ERROR: no script body given for {script_path} — paste it into "
                f"code, set code_url, or upload the .sh file directly to this "
                f"branch before running this workflow."
            )
        uploaded = script_candidates[0]
        code = uploaded.read_text()
        if uploaded != script_path:
            uploaded.rename(script_path)
            print(f"renamed {uploaded} -> {script_path} to match the convention")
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
    else:
        # No attachment_url given -- either there's no attachment, or one
        # was already uploaded directly to this branch (correctly named
        # already, nothing to do here) or under some other name (an
        # unclaimed, non-script-looking leftover -- rename it to match).
        candidates = find_unclaimed_files(script_dir, stem)
        if len(candidates) > 1:
            raise SystemExit(
                f"ERROR: found multiple unrecognized files in {script_dir} that "
                f"might be this script's attachment, not sure which to use: "
                f"{', '.join(p.name for p in candidates)}. Remove the extras, or "
                f"rename the right one to start with '{stem}.' yourself."
            )
        if candidates:
            uploaded = candidates[0]
            ext = guess_extension(uploaded.name)
            if not ext:
                raise SystemExit(
                    f"ERROR: uploaded attachment {uploaded} has no file extension — "
                    f"rename it to include one (e.g. '.tar.gz' or '.zip') before "
                    f"running this workflow."
                )
            attachment_path = script_dir / f"{stem}{ext}"
            uploaded.rename(attachment_path)
            print(f"renamed {uploaded} -> {attachment_path} to match the convention")

    return 0


if __name__ == "__main__":
    sys.exit(main())
