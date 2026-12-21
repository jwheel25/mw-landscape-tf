output "script_ids" {
  description = "Landscape script IDs by title — mainly for debugging `terraform plan` diffs."
  value       = { for title, s in landscape_script_v2.this : title => s.id }
}

output "reboot_profile_ids" {
  description = "Landscape reboot profile IDs by title — mainly for debugging `terraform plan` diffs."
  value       = { for title, p in restapi_object.reboot_profile : title => jsondecode(p.api_response).id }
}

output "upgrade_profile_titles" {
  description = "Upgrade profiles Terraform currently manages, by title — terraform_data has no Landscape-side id to show, since this isn't a real provider resource; see terraform/upgrade_profiles.tf."
  value       = keys(local.upgrade_profiles)
}

output "wsl_profile_ids" {
  description = "Landscape WSL (child instance) profile IDs by title — mainly for debugging `terraform plan` diffs."
  value       = { for title, p in restapi_object.wsl_profile : title => jsondecode(p.api_response).id }
}

output "removal_profile_titles" {
  description = "Removal profiles Terraform currently manages, by title — terraform_data has no Landscape-side id to show, since this isn't a real provider resource; see terraform/removal_profiles.tf."
  value       = keys(local.removal_profiles)
}

output "package_profile_titles" {
  description = "Package profiles Terraform currently manages, by title — terraform_data has no Landscape-side id to show, since this isn't a real provider resource; see terraform/package_profiles.tf."
  value       = keys(local.package_profiles)
}

output "usg_profile_ids" {
  description = "Landscape USG profile IDs by title — mainly for debugging `terraform plan` diffs."
  value       = { for title, p in restapi_object.usg_profile : title => jsondecode(p.api_response).id }
}
