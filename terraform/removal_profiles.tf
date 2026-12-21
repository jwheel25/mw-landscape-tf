# Landscape's "Removal profiles" feature (Profiles > Removal profiles in
# the UI — auto-deregisters computers that haven't exchanged with the
# server in N days) only exists in the legacy v1 action API:
# CreateRemovalProfile, RemoveRemovalProfile (EditRemovalProfile also
# exists, but — same as upgrade_profiles.tf — this still destroys and
# recreates on any change rather than updating in place, for consistency).
# No REST v2 endpoint, no resource in jansdhillon/terraform-provider-landscape.
# Driven here via tools/removal_profile_action.py through a local-exec
# provisioner instead of a real provider resource — see that file's
# comments and removal-profiles/README.md.
locals {
  removal_profiles_manifest = jsondecode(file("${path.module}/.generated/removal_profiles.json"))
  removal_profiles          = { for p in local.removal_profiles_manifest.profiles : p.title => p }
}

resource "terraform_data" "removal_profile" {
  for_each = local.removal_profiles

  input            = jsonencode(each.value)
  triggers_replace = [jsonencode(each.value)]

  # LANDSCAPE_BASE_URL / LANDSCAPE_TOKEN aren't passed here — same reason
  # as upgrade_profiles.tf: a destroy-time provisioner can't reference
  # var.*, and local-exec's child process already inherits Terraform's own
  # OS environment (TF_VAR_landscape_base_url/TF_VAR_landscape_token).
  provisioner "local-exec" {
    command = "py ${path.module}/../tools/removal_profile_action.py create"
    environment = {
      REMOVAL_PROFILE_JSON = jsonencode(each.value)
    }
  }

  # self.input, not each.value — destroy-time provisioners can only
  # reference the resource's own attributes.
  provisioner "local-exec" {
    when    = destroy
    command = "py ${path.module}/../tools/removal_profile_action.py remove"
    environment = {
      REMOVAL_PROFILE_JSON = self.input
    }
  }
}
