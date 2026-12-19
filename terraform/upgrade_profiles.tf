# Landscape's "Upgrade profiles" feature (Profiles > Upgrade profiles in
# the UI — the server's own scheduled package-upgrade mechanism) only
# exists in the legacy v1 action API: CreateUpgradeProfile,
# AssociateUpgradeProfile, RemoveUpgradeProfile. No REST v2 endpoint, no
# resource in jansdhillon/terraform-provider-landscape, unlike reboot or
# script profiles. Driven here via tools/upgrade_profile_action.py through
# a local-exec provisioner instead of a real provider resource.
#
# The legacy API has no update call, only create/remove — so any change to
# a profile's fields replaces it (destroy, then recreate) rather than
# updating in place; triggers_replace on the whole profile JSON matches
# that. The manifest is generated fresh by tools/upgrade_profiles_manifest.py
# before every plan/apply (same pattern as scripts.tf/manifest.json) — see
# upgrade-profiles/README.md.
locals {
  upgrade_profiles_manifest = jsondecode(file("${path.module}/.generated/upgrade_profiles.json"))
  upgrade_profiles          = { for p in local.upgrade_profiles_manifest.profiles : p.title => p }
}

resource "terraform_data" "upgrade_profile" {
  for_each = local.upgrade_profiles

  input            = jsonencode(each.value)
  triggers_replace = [jsonencode(each.value)]

  # LANDSCAPE_BASE_URL / LANDSCAPE_TOKEN aren't passed here — Terraform
  # itself forbids referencing var.* from a destroy-time provisioner (only
  # self/count.index/each.key are allowed there), and a local-exec child
  # process inherits Terraform's own OS environment anyway, which already
  # has TF_VAR_landscape_base_url/TF_VAR_landscape_token set in CI — see
  # tools/upgrade_profile_action.py, which reads those directly.
  provisioner "local-exec" {
    command = "py ${path.module}/../tools/upgrade_profile_action.py create"
    environment = {
      UPGRADE_PROFILE_JSON = jsonencode(each.value)
    }
  }

  # self.input, not each.value — destroy-time provisioners can only
  # reference the resource's own attributes.
  provisioner "local-exec" {
    when    = destroy
    command = "py ${path.module}/../tools/upgrade_profile_action.py remove"
    environment = {
      UPGRADE_PROFILE_JSON = self.input
    }
  }
}
