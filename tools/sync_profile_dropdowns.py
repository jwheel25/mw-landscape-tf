#!/usr/bin/env python3
"""Regenerate the existing_profile dropdown in each create-*-profile.yml
workflow from the profile YAML files actually present in the matching
<type>-profiles/ directory.

GitHub Actions workflow_dispatch choice inputs are static — there is no way
to query the repo when the "Run workflow" form is opened — so this script is
what keeps the dropdown from going stale. Run it (or let CI run it) whenever
a *-profiles/*.yaml file is added, removed, or renamed.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_DIR = ROOT / ".github" / "workflows"

PROFILE_DIRS = {
    "upgrade": "upgrade-profiles",
    "reboot": "reboot-profiles",
    "removal": "removal-profiles",
    "package": "package-profiles",
    "wsl": "wsl-profiles",
    "usg": "usg-profiles",
}

BEGIN = "# BEGIN GENERATED PROFILE LIST - do not edit manually, run tools/sync_profile_dropdowns.py"
END = "# END GENERATED PROFILE LIST"


def list_profiles(dir_name: str) -> "list[str]":
    directory = ROOT / dir_name
    if not directory.exists():
        return []
    return sorted(p.stem for p in directory.glob("*.yaml"))


def sync_workflow(path: pathlib.Path, dir_name: str) -> bool:
    lines = path.read_text().splitlines(keepends=True)

    begin_i = end_i = None
    indent = ""
    for i, line in enumerate(lines):
        if BEGIN in line:
            begin_i = i
            indent = line[: len(line) - len(line.lstrip())]
        elif END in line:
            end_i = i
            break

    if begin_i is None or end_i is None:
        print(f"WARNING: no generated-list markers found in {path}, skipping", file=sys.stderr)
        return False

    new_lines = [f"{indent}{BEGIN}\n", f'{indent}- "(new profile)"\n']
    for name in list_profiles(dir_name):
        new_lines.append(f'{indent}- "{name}"\n')
    new_lines.append(f"{indent}{END}\n")

    updated = lines[:begin_i] + new_lines + lines[end_i + 1 :]
    if updated == lines:
        return False

    path.write_text("".join(updated))
    return True


def main() -> int:
    changed = False
    for profile_type, dir_name in PROFILE_DIRS.items():
        workflow = WORKFLOW_DIR / f"create-{profile_type}-profile.yml"
        if not workflow.exists():
            continue
        if sync_workflow(workflow, dir_name):
            print(f"Updated {workflow}")
            changed = True
    if not changed:
        print("All existing_profile dropdowns already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
