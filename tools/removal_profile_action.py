#!/usr/bin/env python3
"""Create or remove a Landscape removal profile via the legacy v1 action
API — CreateRemovalProfile on create, RemoveRemovalProfile on destroy. See
removal-profiles/README.md: like upgrade profiles, removal profiles have
no REST v2 endpoint and no resource in jansdhillon/terraform-provider-landscape,
so terraform/removal_profiles.tf drives this script directly through a
terraform_data local-exec provisioner instead of a real provider resource.

Unlike upgrade profiles, there's no separate "associate" step — a removal
profile applies automatically to every computer in its access_group.

CreateRemovalProfile takes no "name" parameter, same pattern as
CreateUpgradeProfile — see tools/upgrade_profile_action.py's module
docstring for the fuller story of how that was discovered. The server
derives "name" by slugifying "title" and returns it in the response;
RemoveRemovalProfile references a profile by that name, not by title.
remove() runs in a destroy-time provisioner with no access to create's
response, so (also following upgrade_profile_action.py's pattern) it looks
the profile up by title via GetRemovalProfiles instead, and removes every
match — not just the first — since terraform_data has no real binding to
the Landscape-side object it created, so earlier bugs or partial applies
could in principle leave duplicate-titled profiles behind.

Usage: py tools/removal_profile_action.py create|remove
Reads the profile as JSON from the REMOVAL_PROFILE_JSON env var. Auth comes
from TF_VAR_landscape_base_url / TF_VAR_landscape_token — not passed
explicitly, since local-exec's child process already inherits Terraform's
own OS environment, and a destroy-time provisioner can't reference var.*
directly (see terraform/removal_profiles.tf).
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = "2011-08-01"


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
    profiles = call_action(base_url, token, "GetRemovalProfiles", {})
    names = [p["name"] for p in profiles if p.get("title") == title or p.get("name") == title]
    if not names:
        raise SystemExit(f"ERROR: no removal profile found with title {title!r} via GetRemovalProfiles")
    return names


def create(base_url: str, token: str, profile: dict) -> None:
    params = {
        "title": profile["title"],
        "days_without_exchange": profile["days_without_exchange"],
        "access_group": profile.get("access_group", "global"),
    }
    call_action(base_url, token, "CreateRemovalProfile", params)


def remove(base_url: str, token: str, profile: dict) -> None:
    for name in find_profile_names_by_title(base_url, token, profile["title"]):
        call_action(base_url, token, "RemoveRemovalProfile", {"name": name})


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("create", "remove"):
        raise SystemExit("usage: removal_profile_action.py create|remove")

    base_url = os.environ["TF_VAR_landscape_base_url"]
    token = os.environ["TF_VAR_landscape_token"]
    profile = json.loads(os.environ["REMOVAL_PROFILE_JSON"])

    (create if sys.argv[1] == "create" else remove)(base_url, token, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
