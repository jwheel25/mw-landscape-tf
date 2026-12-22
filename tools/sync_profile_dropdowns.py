#!/usr/bin/env python3
"""Regenerate the existing_profile dropdown in each create-*-profile.yml
workflow from the profile YAML files actually present in the matching
<type>-profiles/ directory, and the existing_script dropdown in
create-script.yml from scripts/<category>/*.meta.yaml.

GitHub Actions workflow_dispatch choice inputs are static — there is no way
to query the repo when the "Run workflow" form is opened — so this script is
what keeps the dropdowns from going stale. Run it (or let CI run it)
whenever a *-profiles/*.yaml or scripts/*/*.meta.yaml file is added,
removed, or renamed.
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

SCRIPT_CATEGORIES = ["enrollment", "install", "uninstall", "config", "maintenance"]

BEGIN = "# BEGIN GENERATED PROFILE LIST - do not edit manually, run tools/sync_profile_dropdowns.py"
END = "# END GENERATED PROFILE LIST"

SCRIPT_BEGIN = "# BEGIN GENERATED SCRIPT LIST - do not edit manually, run tools/sync_profile_dropdowns.py"
SCRIPT_END = "# END GENERATED SCRIPT LIST"


def list_profiles(dir_name: str) -> "list[str]":
    directory = ROOT / dir_name
    if not directory.exists():
        return []
    return sorted(p.stem for p in directory.glob("*.yaml"))


def list_scripts() -> "list[str]":
    names = []
    for category in SCRIPT_CATEGORIES:
        directory = ROOT / "scripts" / category
        if not directory.exists():
            continue
        names.extend(
            f"{category}/{p.name[: -len('.meta.yaml')]}" for p in directory.glob("*.meta.yaml")
        )
    return sorted(names)


def sync_workflow(
    path: pathlib.Path, begin: str, end: str, placeholder: str, names: "list[str]"
) -> bool:
    lines = path.read_text().splitlines(keepends=True)

    begin_i = end_i = None
    indent = ""
    for i, line in enumerate(lines):
        if begin in line:
            begin_i = i
            indent = line[: len(line) - len(line.lstrip())]
        elif end in line:
            end_i = i
            break

    if begin_i is None or end_i is None:
        print(f"WARNING: no generated-list markers found in {path}, skipping", file=sys.stderr)
        return False

    new_lines = [f"{indent}{begin}\n", f'{indent}- "{placeholder}"\n']
    for name in names:
        new_lines.append(f'{indent}- "{name}"\n')
    new_lines.append(f"{indent}{end}\n")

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
        if sync_workflow(workflow, BEGIN, END, "(new profile)", list_profiles(dir_name)):
            print(f"Updated {workflow}")
            changed = True

    script_workflow = WORKFLOW_DIR / "create-script.yml"
    if script_workflow.exists() and sync_workflow(
        script_workflow, SCRIPT_BEGIN, SCRIPT_END, "(new script)", list_scripts()
    ):
        print(f"Updated {script_workflow}")
        changed = True

    if not changed:
        print("All existing_profile/existing_script dropdowns already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
