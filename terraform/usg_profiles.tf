# The manifest is generated fresh by `tools/usg_profiles_manifest.py`
# before every plan/apply (same pattern as reboot_profiles.tf) — see
# usg-profiles/README.md.
locals {
  usg_profiles_manifest = jsondecode(file("${path.module}/.generated/usg_profiles.json"))
  usg_profiles          = { for p in local.usg_profiles_manifest.profiles : p.title => p }
}

# Landscape's v2 REST API has full CRUD-minus-delete for USG profiles
# (POST/GET/PATCH /api/v2/usg-profiles), but jansdhillon/terraform-provider-landscape
# has no dedicated resource for them — same restapi-provider approach as
# reboot_profiles.tf. There's no hard DELETE at all, only
# POST /usg-profiles/<id>:archive (soft-delete), so destroy_path/
# destroy_method/destroy_data override the provider's default DELETE to
# call that archive action instead — confirmed supported by the
# Mastercard/restapi provider's own docs
# (github.com/Mastercard/terraform-provider-restapi/blob/main/docs/resources/object.md).
# "name", "status", "next_run_time", "associated_instances", and
# "last_run_results" are fields Landscape's GET response adds that never
# appear in a create/update body — ignoring them stops every subsequent
# plan from showing a permanent, meaningless diff.
resource "restapi_object" "usg_profile" {
  for_each = local.usg_profiles

  path          = "/v2/usg-profiles"
  update_method = "PATCH"
  ignore_changes_to = [
    "name", "status", "next_run_time", "associated_instances", "last_run_results",
  ]

  destroy_path   = "/v2/usg-profiles/{id}:archive"
  destroy_method = "POST"
  destroy_data   = "{}"

  data = jsonencode({
    title                        = each.value.title
    benchmark                    = each.value.benchmark
    mode                         = each.value.mode
    schedule                     = each.value.schedule
    start_date                   = each.value.start_date
    access_group                 = each.value.access_group
    all_computers                = each.value.all_computers
    tags                         = each.value.tags
    restart_deliver_delay        = each.value.restart_deliver_delay
    restart_deliver_delay_window = each.value.restart_deliver_delay_window
    tailoring_file               = each.value.tailoring_file
  })
}
