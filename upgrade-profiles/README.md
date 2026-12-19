# Upgrade profiles

Each `*.yaml` file here declares one Landscape "Upgrade profile" — the server's own native
scheduled-package-upgrade feature (visible in the Landscape UI under Profiles > Upgrade profiles).
This is a distinct resource from script profiles or reboot profiles, and — unlike either of those —
it only exists in Landscape's legacy v1 action API (`CreateUpgradeProfile`, `AssociateUpgradeProfile`,
`RemoveUpgradeProfile`): there is no REST v2 endpoint and no resource for it in
`jansdhillon/terraform-provider-landscape`. `tools/upgrade_profiles_manifest.py` reads every file
here and writes `terraform/.generated/upgrade_profiles.json`, which `terraform/upgrade_profiles.tf`
applies by driving `tools/upgrade_profile_action.py` through a `local-exec` provisioner instead of a
real provider resource — see that file's comments for why, and for the destroy/recreate-on-change
behavior this implies (the legacy API has no update call).

Fields (see Canonical's legacy upgrade-profiles API docs for the authoritative list):

```yaml
title: "Upgrades | Security Only"        # required — the profile's own title
every: week                              # required — week | hour
on_days: [mo, tu, we, th, fr, sa, su]    # required when every: week — mo/tu/we/th/fr/sa/su
at_hour: 18                              # required — 0-23, UTC (same convention as reboot/script
                                          # profiles; not stated explicitly in Landscape's docs for
                                          # this endpoint either, so verify after the first run)
at_minute: 0                             # optional, default 0
upgrade_type: security                   # required — security | all
deliver_within: 1                        # optional, hours, default 1
deliver_delay_window: 0                  # optional, minutes, default 0
autoremove: false                        # optional, default false
access_group: global                     # optional, default "global"
all_computers: true                      # optional, default false
tags: []                                 # optional — target computers by tag instead of all_computers
```

Remove a file and the next `terraform apply` deletes that profile — same delete-on-removal
behavior as `scripts/` and `reboot-profiles/`.
