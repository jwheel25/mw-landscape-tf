#!/usr/bin/env python3
"""Create or remove a Landscape package profile via the legacy v1 action
API — CreatePackageProfile + AssociatePackageProfile on create,
RemovePackageProfile on destroy. See package-profiles/README.md: like
upgrade/removal profiles, package profiles have no REST v2 endpoint and no
resource in jansdhillon/terraform-provider-landscape, so
terraform/package_profiles.tf drives this script directly through a
terraform_data local-exec provisioner instead of a real provider resource.

CreatePackageProfile takes no "name" parameter, same pattern as
CreateUpgradeProfile/CreateRemovalProfile — see
tools/upgrade_profile_action.py's module docstring for the fuller story of
how that was discovered. The server derives "name" by slugifying "title"
and returns it in the response; AssociatePackageProfile/RemovePackageProfile
reference a profile by that name, not by title.

Constraints are passed as a list-valued "constraints" parameter using the
AWS-Query-style `name.1=a&name.2=b` encoding the legacy API expects (same
as on_days/tags elsewhere in this repo's legacy-API scripts), each entry
already in the server's own "depends <pkg>" / "conflicts <pkg> <op>
<version>" string format — see package-profiles/README.md.

Usage: py tools/package_profile_action.py create|remove
Reads the profile as JSON from the PACKAGE_PROFILE_JSON env var. Auth comes
from TF_VAR_landscape_base_url / TF_VAR_landscape_token — not passed
explicitly, since local-exec's child process already inherits Terraform's
own OS environment, and a destroy-time provisioner can't reference var.*
directly (see terraform/package_profiles.tf).
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = "2011-08-01"


def encode_list(params: dict, name: str, values: list) -> None:
    for i, value in enumerate(values, start=1):
        params[f"{name}.{i}"] = value


def call_action(base_url: str, token: str, action: str, params: dict) -> dict:
    query = {"action": action, "version": API_VERSION, **params}
    url = f"{base_url}/api/?{urllib.parse.urlencode(query)}"
    req = urllib.request.Request(url, method="GET", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"ERROR: {action} failed ({e.code}): {e.read().decode(errors='replace')}")


def find_profile_names_by_title(base_url: str, token: str, title: str) -> "list[str]":
    profiles = call_action(base_url, token, "GetPackageProfiles", {})
    names = [p["name"] for p in profiles if p.get("title") == title or p.get("name") == title]
    if not names:
        raise SystemExit(f"ERROR: no package profile found with title {title!r} via GetPackageProfiles")
    return names


def create(base_url: str, token: str, profile: dict) -> None:
    params = {
        "title": profile["title"],
        "description": profile["description"],
        "access_group": profile.get("access_group", "global"),
    }
    if profile.get("constraints"):
        encode_list(params, "constraints", profile["constraints"])
    result = call_action(base_url, token, "CreatePackageProfile", params)
    # Same inconsistent-shape situation as CreateUpgradeProfile — see
    # tools/upgrade_profile_action.py's create() comment.
    created = result[0] if isinstance(result, list) else result
    name = created["name"]

    assoc_params = {"name": name}
    if profile.get("all_computers"):
        assoc_params["all_computers"] = "true"
    elif profile.get("tags"):
        encode_list(assoc_params, "tags", profile["tags"])
    call_action(base_url, token, "AssociatePackageProfile", assoc_params)


def remove(base_url: str, token: str, profile: dict) -> None:
    for name in find_profile_names_by_title(base_url, token, profile["title"]):
        call_action(base_url, token, "RemovePackageProfile", {"name": name})


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("create", "remove"):
        raise SystemExit("usage: package_profile_action.py create|remove")

    base_url = os.environ["TF_VAR_landscape_base_url"]
    token = os.environ["TF_VAR_landscape_token"]
    profile = json.loads(os.environ["PACKAGE_PROFILE_JSON"])

    (create if sys.argv[1] == "create" else remove)(base_url, token, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
