#!/usr/bin/env python3
"""Create or remove a Landscape upgrade profile via the legacy v1 action
API — CreateUpgradeProfile + AssociateUpgradeProfile on create,
RemoveUpgradeProfile on destroy. See upgrade-profiles/README.md: unlike
reboot or script profiles, upgrade profiles have no REST v2 endpoint and
no resource in jansdhillon/terraform-provider-landscape, so
terraform/upgrade_profiles.tf drives this script directly through a
terraform_data local-exec provisioner instead of a real provider resource.

These calls carry no attachments and stay far under any URL length limit,
so — unlike script/attachment creation — they're issued as plain GETs
straight to the real Landscape server; tools/legacy_action_shim.py's
GET-to-POST conversion isn't needed here.

List-valued parameters (on_days, tags) use the AWS-Query-style
`name.1=a&name.2=b` encoding the legacy API expects (confirmed against the
landscape-api-py3 reference client's _encode_list()), not a JSON array or
repeated bare keys.

CreateUpgradeProfile does NOT take a "name" parameter — confirmed against
Canonical's own authoritative docs page
(documentation.ubuntu.com/landscape/reference/api/legacy-api-endpoints/upgrade-profiles/),
which lists only "title" as the identifying input. A real run sending an
explicit "name" failed outright with "The parameter name is not recognized"
/ UnknownParameter. The server derives "name" itself by slugifying "title"
server-side and returns it in the response body alongside the title (e.g.
title "Test 1" -> response {"id":1,"title":"Test 1","name":"test-1",...}).
AssociateUpgradeProfile and RemoveUpgradeProfile both reference a profile by
that server-assigned "name", not by title, so this script must use the
exact value the server returned rather than guessing a slug locally.

create() captures that name from CreateUpgradeProfile's response and reuses
it immediately for AssociateUpgradeProfile. remove() runs in a destroy-time
provisioner with no access to create's response (terraform_data's
self.input on destroy is only the original profile JSON we fed in, nothing
persisted from create), so it can't know the server-assigned name locally
either — it looks the profile up by title via GetUpgradeProfiles instead.

terraform_data has no real binding to the remote Landscape object (it's not
a genuine provider resource with its own read/refresh), so a failed or
retried apply can leave orphaned duplicate profiles under the same title
with nothing in Terraform state pointing at the extras. Both remove() and
create() therefore treat "every profile with this title" as the unit of
work, not "the one profile this resource created" — remove() deletes all
matches on destroy, and create() defensively deletes any pre-existing
matches before creating a fresh one, so a destroy+recreate (e.g. via
`terraform apply -replace=...`) also self-heals any orphans left over from
before, instead of just adding to them.

Usage: py tools/upgrade_profile_action.py create|remove
Reads the profile as JSON from the UPGRADE_PROFILE_JSON env var. Auth comes
from TF_VAR_landscape_base_url / TF_VAR_landscape_token — not passed
explicitly, since local-exec's child process already inherits Terraform's
own OS environment, and a destroy-time provisioner can't reference var.*
directly (see terraform/upgrade_profiles.tf).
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
    profiles = call_action(base_url, token, "GetUpgradeProfiles", {})
    return [p["name"] for p in profiles if p.get("title") == title or p.get("name") == title]


def remove_all_by_title(base_url: str, token: str, title: str) -> None:
    for name in find_profile_names_by_title(base_url, token, title):
        call_action(base_url, token, "RemoveUpgradeProfile", {"name": name})


def create(base_url: str, token: str, profile: dict) -> None:
    # Clear out any pre-existing profile(s) under this title first — see the
    # module docstring on terraform_data's lack of real remote binding. This
    # makes a destroy+recreate (or a first-time create that lands on top of
    # orphans from a previous failed apply) self-healing instead of just
    # adding yet another duplicate.
    remove_all_by_title(base_url, token, profile["title"])

    params = {
        "title": profile["title"],
        "every": profile["every"],
        "at_hour": profile["at_hour"],
        "at_minute": profile.get("at_minute", 0),
        "upgrade_type": profile["upgrade_type"],
        "deliver_within": profile.get("deliver_within", 1),
        "deliver_delay_window": profile.get("deliver_delay_window", 0),
        "autoremove": str(profile.get("autoremove", False)).lower(),
        "access_group": profile.get("access_group", "global"),
    }
    if profile.get("on_days"):
        encode_list(params, "on_days", profile["on_days"])
    result = call_action(base_url, token, "CreateUpgradeProfile", params)
    # CreateUpgradeProfile returns the new object wrapped in a one-element
    # list; AssociateUpgradeProfile (below) returns a bare object instead —
    # the legacy API's response shape isn't consistent across actions.
    created = result[0] if isinstance(result, list) else result
    name = created["name"]

    assoc_params = {"name": name}
    if profile.get("all_computers"):
        assoc_params["all_computers"] = "true"
    elif profile.get("tags"):
        encode_list(assoc_params, "tags", profile["tags"])
    call_action(base_url, token, "AssociateUpgradeProfile", assoc_params)


def remove(base_url: str, token: str, profile: dict) -> None:
    remove_all_by_title(base_url, token, profile["title"])


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("create", "remove"):
        raise SystemExit("usage: upgrade_profile_action.py create|remove")

    base_url = os.environ["TF_VAR_landscape_base_url"]
    token = os.environ["TF_VAR_landscape_token"]
    profile = json.loads(os.environ["UPGRADE_PROFILE_JSON"])

    (create if sys.argv[1] == "create" else remove)(base_url, token, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
