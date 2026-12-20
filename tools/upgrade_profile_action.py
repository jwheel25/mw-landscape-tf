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

CreateUpgradeProfile takes "title" only — it has no "name" parameter at
all (confirmed against the real generated params struct in
jansdhillon/landscape-go-api-client's client.gen.go; sending one gets
"The parameter name is not recognized"/UnknownParameter). The server
derives "name" itself by lowercasing "title" and collapsing every run of
non-alphanumeric characters to a single hyphen — confirmed against
Canonical's own docs example response, which creates with title="Test 1"
and gets back both "title": "Test 1" and an auto "name": "test-1".
AssociateUpgradeProfile and RemoveUpgradeProfile both reference a profile
by that derived "name", not by title — so this script computes the same
slug locally (via slugify(), matching the server's own algorithm) and
uses it for every call except CreateUpgradeProfile itself. A first real
run here sent only "title" to Create then "title" (unslugified) as the
"name" to Associate, which failed ("No upgrade profile found with name
'<our title string>'") since the server's real derived name didn't match
the raw title text.

Usage: py tools/upgrade_profile_action.py create|remove
Reads the profile as JSON from the UPGRADE_PROFILE_JSON env var. Auth comes
from TF_VAR_landscape_base_url / TF_VAR_landscape_token — not passed
explicitly, since local-exec's child process already inherits Terraform's
own OS environment, and a destroy-time provisioner can't reference var.*
directly (see terraform/upgrade_profiles.tf).
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = "2011-08-01"


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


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


def create(base_url: str, token: str, profile: dict) -> None:
    name = slugify(profile["title"])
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
    call_action(base_url, token, "CreateUpgradeProfile", params)

    assoc_params = {"name": name}
    if profile.get("all_computers"):
        assoc_params["all_computers"] = "true"
    elif profile.get("tags"):
        encode_list(assoc_params, "tags", profile["tags"])
    call_action(base_url, token, "AssociateUpgradeProfile", assoc_params)


def remove(base_url: str, token: str, profile: dict) -> None:
    call_action(base_url, token, "RemoveUpgradeProfile", {"name": slugify(profile["title"])})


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
