# The manifest is generated fresh by `tools/wsl_profiles_manifest.py`
# before every plan/apply (same pattern as reboot_profiles.tf) — see
# wsl-profiles/README.md.
locals {
  wsl_profiles_manifest = jsondecode(file("${path.module}/.generated/wsl_profiles.json"))
  wsl_profiles          = { for p in local.wsl_profiles_manifest.profiles : p.title => p }
}

# Landscape's v2 REST API has full CRUD for WSL ("Child Instance") profiles
# (POST/GET/PATCH/DELETE /api/v2/child-instance-profiles), but
# jansdhillon/terraform-provider-landscape has no dedicated resource for
# them — same restapi-provider approach as reboot_profiles.tf.
#
# image_name/image_source/cloud_init_contents aren't accepted by the PATCH
# endpoint at all (create-only, per Landscape's own docs) — Landscape just
# silently keeps the old values, so Terraform must never send a PATCH that
# "changes" them or every subsequent plan would show a diff PATCH can't
# actually satisfy. They're listed in ignore_changes_to for that reason.
# `replace_triggered_by` can't be used to force a destroy+recreate instead,
# since it only accepts references to resource attributes/count.index/
# each.key, not arbitrary each.value.* map lookups — so changing any of
# these three in a YAML file requires manually running
# `terraform apply -replace='restapi_object.wsl_profile["<title>"]'`.
resource "restapi_object" "wsl_profile" {
  for_each = local.wsl_profiles

  path              = "/v2/child-instance-profiles"
  update_method     = "PATCH"
  ignore_changes_to = ["name", "status", "associated_instances", "image_name", "image_source", "cloud_init_contents"]

  data = jsonencode({
    title                  = each.value.title
    description            = each.value.description
    image_name             = each.value.image_name
    image_source           = each.value.image_source
    cloud_init_contents    = each.value.cloud_init_contents
    only_landscape_created = each.value.only_landscape_created
    access_group           = each.value.access_group
    all_computers          = each.value.all_computers
    tags                   = each.value.tags
  })
}
