# Landscape's "Package profiles" feature (Profiles > Package profiles in
# the UI — package depends/conflicts constraint compliance, not a simple
# install job despite the name) only exists in the legacy v1 action API:
# CreatePackageProfile, AssociatePackageProfile, RemovePackageProfile. No
# REST v2 endpoint, no resource in jansdhillon/terraform-provider-landscape.
# Same terraform_data + local-exec pattern as upgrade_profiles.tf — see
# tools/package_profile_action.py and package-profiles/README.md.
locals {
  package_profiles_manifest = jsondecode(file("${path.module}/.generated/package_profiles.json"))
  package_profiles          = { for p in local.package_profiles_manifest.profiles : p.title => p }
}

resource "terraform_data" "package_profile" {
  for_each = local.package_profiles

  input            = jsonencode(each.value)
  triggers_replace = [jsonencode(each.value)]

  # LANDSCAPE_BASE_URL / LANDSCAPE_TOKEN aren't passed here — same reason
  # as upgrade_profiles.tf: a destroy-time provisioner can't reference
  # var.*, and local-exec's child process already inherits Terraform's own
  # OS environment (TF_VAR_landscape_base_url/TF_VAR_landscape_token).
  provisioner "local-exec" {
    command = "py ${path.module}/../tools/package_profile_action.py create"
    environment = {
      PACKAGE_PROFILE_JSON = jsonencode(each.value)
    }
  }

  # self.input, not each.value — destroy-time provisioners can only
  # reference the resource's own attributes.
  provisioner "local-exec" {
    when    = destroy
    command = "py ${path.module}/../tools/package_profile_action.py remove"
    environment = {
      PACKAGE_PROFILE_JSON = self.input
    }
  }
}
