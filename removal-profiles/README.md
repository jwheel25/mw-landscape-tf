# Removal profiles

Each `*.yaml` file here declares one Landscape "Removal profile" — despite the name, this is NOT
a scheduled package-removal job (that's what `package-profiles/`'s constraints are closer to).
A removal profile is Landscape's auto-deregistration rule: any computer in a given access group
that hasn't exchanged with the server in `days_without_exchange` days gets removed from
Landscape automatically. Like `upgrade-profiles/`, this only exists in Landscape's legacy v1
action API (`CreateRemovalProfile`/`EditRemovalProfile`/`RemoveRemovalProfile`/
`GetRemovalProfiles`) — no REST v2 endpoint, no resource in
`jansdhillon/terraform-provider-landscape`. `tools/removal_profiles_manifest.py` reads every file
here and writes `terraform/.generated/removal_profiles.json`, which `terraform/removal_profiles.tf`
applies by driving `tools/removal_profile_action.py` through a `terraform_data` `local-exec`
provisioner instead of a real resource — see that file's comments.

Unlike upgrade profiles, there's no separate "associate" call — a removal profile applies
automatically to every computer in its `access_group`, so there's no `all_computers`/`tags`
field here at all.

`EditRemovalProfile` genuinely exists (unlike upgrade profiles' legacy API), but this still uses
the same destroy+recreate-on-change pattern as `upgrade-profiles/` for consistency and
simplicity, not an in-place update.

Fields (see Canonical's legacy removal-profiles API docs for the authoritative list):

```yaml
title: "Deregister stale dev instances"   # required
days_without_exchange: 30                 # required — integer, 1-3650
access_group: global                      # optional, default "global" — this profile applies to
                                           # every computer in this access group, no other targeting
```

Remove a file and the next `terraform apply` deletes that profile — same delete-on-removal
behavior as `scripts/` and `upgrade-profiles/`.
