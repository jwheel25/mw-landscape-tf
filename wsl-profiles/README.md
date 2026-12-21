# WSL profiles

Each `*.yaml` file here declares one Landscape "WSL profile" (Landscape's own docs call these
"Child Instance Profiles") — provisions a Windows Subsystem for Linux image on targeted Windows
computers. `tools/wsl_profiles_manifest.py` reads every file here and writes
`terraform/.generated/wsl_profiles.json`, which `terraform/wsl_profiles.tf` applies via the
generic `restapi` Terraform provider — same pattern as `reboot-profiles/`, since Landscape's v2
REST API has full CRUD here (`/api/v2/child-instance-profiles`) but no dedicated resource exists
in `jansdhillon/terraform-provider-landscape`.

Requires `wsl_management = true` under `[features]` in Landscape's own `service.conf` — if that's
not enabled server-side, every call here 404s regardless of what Terraform sends.

`image_name`/`image_source`/`cloud_init_contents` are create-only — Landscape's `PATCH` endpoint
doesn't accept them, so a plain `terraform apply` can't change them at all once a profile exists
(see `terraform/wsl_profiles.tf`). Changing any of those three in a YAML file requires manually
running `terraform apply -replace='restapi_object.wsl_profile["<title>"]'` to force a
destroy+recreate.

Fields (see Canonical's Child Instance Profiles REST API docs for the authoritative list):

```yaml
title: "Ubuntu 24.04 WSL"                 # required
description: "Standard dev WSL image"     # required
image_name: "Ubuntu-24.04"                # required — create-only, see note above
image_source: ""                          # optional — rootfs URL/path, create-only
cloud_init_contents: ""                   # optional — base64, create-only
only_landscape_created: false             # optional, default false
access_group: global                      # optional, default "global"
all_computers: true                       # optional, default false
tags: []                                  # optional — target computers by tag instead of all_computers
```

Remove a file and the next `terraform apply` deletes that profile — same delete-on-removal
behavior as `scripts/` and `reboot-profiles/`.
