# Package profiles

Each `*.yaml` file here declares one Landscape "Package profile". Despite the name, this is NOT
a simple "install these packages" job — it's a package **constraint/compliance** check: a set of
`depends`/`conflicts` rules that targeted computers are checked against (and can be reported as
compliant/non-compliant), closer to policy enforcement than a one-shot install. Like
`upgrade-profiles/` and `removal-profiles/`, this only exists in Landscape's legacy v1 action API
(`CreatePackageProfile`/`AssociatePackageProfile`/`DisassociatePackageProfile`/
`EditPackageProfile`/`RemovePackageProfile`/`GetPackageProfiles`) — no REST v2 endpoint, no
resource in `jansdhillon/terraform-provider-landscape`. `tools/package_profiles_manifest.py`
reads every file here and writes `terraform/.generated/package_profiles.json`, which
`terraform/package_profiles.tf` applies by driving `tools/package_profile_action.py` through a
`terraform_data` `local-exec` provisioner instead of a real resource — see that file's comments.

Same destroy+recreate-on-change pattern as `upgrade-profiles/`/`removal-profiles/` (even though
`EditPackageProfile` exists), for consistency and simplicity.

Fields (see Canonical's legacy package-profiles API docs for the authoritative list):

```yaml
title: "No vulnerable openssl"             # required
description: "Block known-bad openssl"     # required
access_group: global                       # optional, default "global"
constraints:                               # optional — "depends <pkg>" or "conflicts <pkg> <op> <version>"
  - "depends openssl"
  - "conflicts openssl < 3.0.2-0ubuntu1.10"
all_computers: true                        # optional, default false
tags: []                                   # optional — target computers by tag instead of all_computers
```

`source_computer_id`/`material` (seeding constraints from an existing computer's installed
packages, or from a `dpkg --get-selections`-style dump) are a real part of this API but aren't
exposed here — every constraint is spelled out explicitly in `constraints` instead, so the YAML
file stays the single source of truth without depending on some computer's current state.

Remove a file and the next `terraform apply` deletes that profile — same delete-on-removal
behavior as `scripts/` and `upgrade-profiles/`.
