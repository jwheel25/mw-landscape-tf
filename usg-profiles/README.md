# USG profiles

Each `*.yaml` file here declares one Landscape "USG profile" (USG = Ubuntu Security Guide) — runs
a compliance benchmark (CIS, DISA-STIG, etc.) against targeted computers on a schedule, in audit
or fix mode. `tools/usg_profiles_manifest.py` reads every file here and writes
`terraform/.generated/usg_profiles.json`, which `terraform/usg_profiles.tf` applies via the
generic `restapi` Terraform provider — same pattern as `reboot-profiles/`, since Landscape's v2
REST API has full CRUD here (`/api/v2/usg-profiles`) but no dedicated resource exists in
`jansdhillon/terraform-provider-landscape`.

Landscape has no hard `DELETE` for USG profiles — only `POST /usg-profiles/<id>:archive`
(soft-delete). `terraform/usg_profiles.tf` overrides the `restapi` provider's destroy behavior to
call that archive endpoint instead of a `DELETE`, so removing a file here archives the profile
rather than actually deleting it — the archived profile stays visible in Landscape's own history,
it's just no longer active/scheduled.

Fields (see Canonical's USG profiles REST API docs for the authoritative list):

```yaml
title: "Weekly DISA-STIG audit"           # required
benchmark: disa_stig                      # required — e.g. disa_stig, cis
mode: audit                               # required — audit | fix-audit | fix-restart-audit
schedule: "RRULE:FREQ=WEEKLY"             # required — RFC 5545 RRULE, no more frequent than weekly
start_date: "2026-01-05T00:00:00Z"        # required — ISO 8601
access_group: global                      # optional, default "global"
all_computers: true                       # optional, default false
tags: []                                  # optional — target computers by tag instead of all_computers
restart_deliver_delay: 0                  # optional, hours — only meaningful for fix-restart-audit
restart_deliver_delay_window: 0           # optional, minutes — only meaningful for fix-restart-audit
tailoring_file: ""                        # optional — inline XML; overrides `benchmark` when set
```

Remove a file and the next `terraform apply` archives that profile in Landscape — not a true
delete, see above.
