#!/usr/bin/env python3
"""Import pre-existing Landscape scripts into Terraform state before apply.

The `landscape_script_v2` resource's Create call fails outright — "Script
with specified title is already present" — if a script with that title
already exists in Landscape but isn't tracked in Terraform state yet. That
happens any time state is lost, out of date, or a previous apply partially
succeeded before failing. Rather than erroring, find any manifest script
that already exists in Landscape and add it straight into Terraform state,
so the next `terraform plan`/`apply` treats it as an in-place update (or a
no-op, if nothing changed) instead of a doomed create.

This does NOT use `terraform import`. That resource's ImportState is
implemented as `resource.ImportStatePassthroughID`, which hands the CLI's
raw string import ID straight to the schema's `id` attribute — but `id` is
typed Int64, not String, so the provider's own framework crashes trying to
convert a tftypes.String into an Int64 ("can't unmarshal tftypes.String
into *big.Float"). This is an upstream bug in the provider, not fixable
from here, and terraform import always passes a string ID, so there's no
invocation that avoids it.

Instead, each title's Landscape-side state is checked directly, every run
— not just for titles missing from Terraform state. `GET /api/v2/scripts`
returns scripts of any status (active, redacted, archived), and `redact`
deletes a script's code and makes it permanently inactive (Landscape's own
docs call it "similar to a DELETE"), so a title can end up with no active
script at all, or a stale state entry can point at an id that's since been
redacted — editing a redacted script fails outright ("Editing scripts is
not permitted on redacted scripts"). So for every desired title: if state
is tracking an id that no longer matches Landscape's current *active*
script for that title, the stale state entry is dropped; if an active
script exists and isn't tracked, it's fetched in full from
`GET /api/scripts/{id}` (the same endpoint the provider's own Read function
uses) and written directly into the local state file's JSON — replicating
Read's own value-construction rules (see v2ScriptToResourceState in the
provider's script_v2_resource.go) so the result is exactly what a working
import would have produced. Any field this script gets slightly wrong is
self-correcting: the very next `terraform plan`/`apply` refreshes every
tracked resource via that same (working) Read function before diffing. If
a title has no active script at all, it's left alone for a plain `create`.

Required environment variables (same ones the provider block reads):
  LANDSCAPE_BASE_URL     e.g. https://landscape.example.org (no /api suffix)
  LANDSCAPE_ACCESS_KEY
  LANDSCAPE_SECRET_KEY
  TF_STATE_FILE          e.g. development.tfstate.plain — the plaintext
                          state file path passed to `terraform init
                          -backend-config="path=..."`, relative to terraform/

Also prunes stale `landscape_script_v2_attachment` state entries for the
same reason: the provider's Read for that resource doesn't treat a 404 as
"gone, plan a create" — it errors the whole apply outright ("Attachment
not found"), even for an attachment being destroyed anyway (e.g. one whose
filename changed because it's no longer split into a .partNNN chunk — see
tools/terraform_manifest.py's chunk-size history). Checking
`GET /api/scripts/{script_id}/attachments/{id}` — the same endpoint the
provider's own Read calls — directly before apply, and dropping any
instance that 404s, sidesteps the hard failure the same way the script
side does above.

Pruning a stale *state* entry doesn't touch the attachment actually sitting
in Landscape, though — it was only ever dropped from Terraform's view. If a
later chunking run reuses the same filename (chunk counts/boundaries are a
function of file size and LANDSCAPE_ATTACHMENT_CHUNK_BYTES, so e.g.
"install-absolute.tar.gz.part000" can recur across unrelated chunkings),
the provider's Create then fails outright too — "an attachment with a name
of '<filename>' already exists for script '<id>'"/DuplicateScriptAttachment
— since Landscape itself still has the old orphan under that name. Before
apply, for every active script, any live Landscape attachment whose
filename matches one Terraform now wants to create (desired-but-untracked)
is deleted via the legacy RemoveScriptAttachment action (script_id +
filename — the same call the provider's own attachment Delete makes, per
ScriptV2AttachmentResource.Delete in script_v2_attachment_resource.go), so
the next `apply` creates a clean copy instead of colliding with the orphan.
"""
import json
import os
import sys
from pathlib import Path

import requests

TERRAFORM_DIR = Path(__file__).resolve().parent.parent / "terraform"
MANIFEST_PATH = TERRAFORM_DIR / ".generated" / "manifest.json"
RESOURCE_TYPE = "landscape_script_v2"
RESOURCE_NAME = "this"
ATTACHMENT_RESOURCE_TYPE = "landscape_script_v2_attachment"
PROVIDER_ADDRESS = 'provider["registry.terraform.io/jansdhillon/landscape"]'
PAGE_LIMIT = 1000
LEGACY_API_VERSION = "2011-08-01"


def login(base_url: str, access_key: str, secret_key: str) -> str:
    resp = requests.post(
        f"{base_url}/api/login/access-key",
        json={"access_key": access_key, "secret_key": secret_key},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["token"]


def list_v2_scripts(base_url: str, token: str) -> "list[dict]":
    scripts = []
    offset = 0
    headers = {"Authorization": f"Bearer {token}"}
    while True:
        resp = requests.get(
            f"{base_url}/api/v2/scripts",
            params={"script_type": "v2", "limit": PAGE_LIMIT, "offset": offset},
            headers=headers,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        scripts.extend(data["results"])
        if not data.get("next"):
            break
        offset += PAGE_LIMIT
    return scripts


def get_script_detail(base_url: str, token: str, script_id: int) -> dict:
    resp = requests.get(
        f"{base_url}/api/scripts/{script_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def build_attributes(detail: dict) -> dict:
    """Mirrors v2ScriptToResourceState's value-construction rules exactly,
    so the hand-built state entry matches what a working `terraform import`
    would have produced."""
    interpreter = detail.get("interpreter")
    code = detail.get("code")
    created_by = detail.get("created_by")
    last_edited_by = detail.get("last_edited_by")
    attachments = detail.get("attachments")
    script_profiles = detail.get("script_profiles")

    return {
        "id": detail["id"],
        "title": detail.get("title"),
        "access_group": detail.get("access_group"),
        "code": f"#!{interpreter}\n{code}" if interpreter is not None and code is not None else None,
        "created_at": detail.get("created_at"),
        "created_by": (
            {"id": created_by.get("id"), "name": created_by.get("name")} if created_by else None
        ),
        "last_edited_at": detail.get("last_edited_at"),
        "status": detail.get("status"),
        "version_number": detail.get("version_number"),
        "username": detail.get("username"),
        "time_limit": detail.get("time_limit"),
        "is_editable": detail.get("is_editable"),
        "is_executable": detail.get("is_executable"),
        "is_redactable": detail.get("is_redactable"),
        "last_edited_by": (
            {"id": last_edited_by.get("id"), "name": last_edited_by.get("name")}
            if last_edited_by
            else None
        ),
        "attachments": (
            [{"id": a.get("id"), "filename": a.get("filename")} for a in attachments]
            if attachments is not None
            else None
        ),
        "script_profiles": (
            [{"id": sp.get("id"), "title": sp.get("title")} for sp in script_profiles]
            if script_profiles is not None
            else None
        ),
    }


def load_state(path: Path) -> dict:
    if not path.exists():
        print(f"ERROR: state file {path} doesn't exist — run `terraform init` first")
        raise SystemExit(1)
    return json.loads(path.read_text())


def resource_block(state: dict) -> "dict | None":
    for res in state.get("resources", []):
        if res.get("type") == RESOURCE_TYPE and res.get("name") == RESOURCE_NAME:
            return res
    return None


def tracked_instances(state: dict) -> "dict[str, dict]":
    res = resource_block(state)
    if res is None:
        return {}
    return {inst["index_key"]: inst for inst in res.get("instances", [])}


def attachment_resource_block(state: dict) -> "dict | None":
    for res in state.get("resources", []):
        if res.get("type") == ATTACHMENT_RESOURCE_TYPE and res.get("name") == RESOURCE_NAME:
            return res
    return None


def attachment_exists(base_url: str, token: str, script_id: int, attachment_id: int) -> bool:
    resp = requests.get(
        f"{base_url}/api/scripts/{script_id}/attachments/{attachment_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    if resp.status_code == 404:
        return False
    resp.raise_for_status()
    return True


def prune_stale_attachments(state: dict, base_url: str, token: str) -> int:
    resource = attachment_resource_block(state)
    if resource is None:
        return 0

    dropped = 0
    for inst in list(resource.get("instances", [])):
        attrs = inst.get("attributes", {})
        script_id = attrs.get("script_id")
        attachment_id = attrs.get("id")
        if script_id is None or attachment_id is None:
            continue
        if not attachment_exists(base_url, token, script_id, attachment_id):
            print(
                f"dropping stale attachment state entry: {inst['index_key']} "
                f"(script_id={script_id}, id={attachment_id})"
            )
            resource["instances"].remove(inst)
            dropped += 1
    return dropped


def remove_attachment(base_url: str, token: str, script_id: int, filename: str) -> None:
    resp = requests.get(
        f"{base_url}/api/",
        params={
            "action": "RemoveScriptAttachment",
            "version": LEGACY_API_VERSION,
            "script_id": script_id,
            "filename": filename,
        },
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()


def delete_orphaned_attachments(
    state: dict, base_url: str, token: str, manifest: dict, existing_by_title: "dict[str, int]"
) -> int:
    tracked_attachment_keys = {
        inst["index_key"] for inst in (attachment_resource_block(state) or {}).get("instances", [])
    }

    deleted = 0
    for script in manifest["scripts"]:
        title = script["title"]
        script_id = existing_by_title.get(title)
        desired_filenames = {a["filename"] for a in script.get("attachments", [])}
        if script_id is None or not desired_filenames:
            continue

        detail = get_script_detail(base_url, token, script_id)
        for live in detail.get("attachments") or []:
            filename = live.get("filename")
            if filename not in desired_filenames:
                continue
            if f"{title}/{filename}" in tracked_attachment_keys:
                continue  # already tracked — apply will reconcile/replace it normally
            print(
                f"deleting orphaned attachment: {title}/{filename} "
                f"(script_id={script_id}, id={live.get('id')}) — untracked but name collides"
            )
            remove_attachment(base_url, token, script_id, filename)
            deleted += 1
    return deleted


def adopt(state: dict, title: str, attributes: dict) -> None:
    resource = resource_block(state)
    if resource is None:
        resource = {
            "mode": "managed",
            "type": RESOURCE_TYPE,
            "name": RESOURCE_NAME,
            "provider": PROVIDER_ADDRESS,
            "instances": [],
        }
        state.setdefault("resources", []).append(resource)

    resource["instances"].append(
        {
            "index_key": title,
            "schema_version": 0,
            "attributes": attributes,
            "sensitive_attributes": [],
        }
    )


def main() -> int:
    base_url = os.environ.get("LANDSCAPE_BASE_URL")
    access_key = os.environ.get("LANDSCAPE_ACCESS_KEY")
    secret_key = os.environ.get("LANDSCAPE_SECRET_KEY")
    state_file = os.environ.get("TF_STATE_FILE")
    if not all([base_url, access_key, secret_key, state_file]):
        print(
            "ERROR: LANDSCAPE_BASE_URL, LANDSCAPE_ACCESS_KEY, LANDSCAPE_SECRET_KEY, "
            "TF_STATE_FILE must be set"
        )
        return 1

    state_path = TERRAFORM_DIR / state_file
    manifest = json.loads(MANIFEST_PATH.read_text())
    desired_titles = {s["title"] for s in manifest["scripts"]}

    token = login(base_url, access_key, secret_key)
    # script_type=v2 returns scripts of any status (active, redacted,
    # archived), not just live ones — a title can collide with a stale
    # redacted copy left over from an earlier failed/retried run. `redact`
    # deletes the code and is effectively a permanent delete (Landscape's
    # own docs call it "similar to a DELETE"), so a redacted script can
    # never be adopted — editing one fails outright ("Editing scripts is
    # not permitted on redacted scripts"). Only ever adopt the active one;
    # if there isn't one, let Terraform create a fresh script instead
    # (redaction frees up the title for reuse).
    all_v2_scripts = list_v2_scripts(base_url, token)

    # Debug: show every raw candidate for a desired title, so if the
    # status filter below ever stops matching reality (wrong field name,
    # different casing/value, server changes), the actual API response
    # is visible in the run log instead of a silent empty match.
    for s in all_v2_scripts:
        if s.get("title") in desired_titles:
            print(f"candidate: {json.dumps(s)}")

    existing_by_title = {
        s["title"]: s["id"] for s in all_v2_scripts if (s.get("status") or "").lower() == "active"
    }

    state = load_state(state_path)

    adopted = 0
    dropped = 0
    for title in sorted(desired_titles):
        active_id = existing_by_title.get(title)
        tracked = tracked_instances(state).get(title)
        tracked_id = tracked["attributes"].get("id") if tracked else None

        if tracked is not None and tracked_id != active_id:
            # Stale — either redacted since this was tracked, or tracking
            # a different id than Landscape's current active script.
            # Drop it so it's re-adopted (or freshly created) below.
            print(f"dropping stale state entry: {title} (tracked id={tracked_id}, active id={active_id})")
            resource_block(state)["instances"].remove(tracked)
            tracked = None
            dropped += 1

        if tracked is not None:
            continue  # already correctly tracked — apply will reconcile in place
        if active_id is None:
            continue  # not active in Landscape — a plain `create` handles it

        print(f"adopting: {title} (id={active_id})")
        detail = get_script_detail(base_url, token, active_id)
        adopt(state, title, build_attributes(detail))
        adopted += 1

    attachment_dropped = prune_stale_attachments(state, base_url, token)
    attachment_deleted = delete_orphaned_attachments(state, base_url, token, manifest, existing_by_title)

    if adopted or dropped or attachment_dropped:
        state["serial"] = state.get("serial", 0) + 1
        state_path.write_text(json.dumps(state, indent=2) + "\n")

    print(
        f"Adopted {adopted}, dropped {dropped} stale script(s), "
        f"pruned {attachment_dropped} stale attachment state entr(ies), "
        f"deleted {attachment_deleted} orphaned Landscape attachment(s)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
