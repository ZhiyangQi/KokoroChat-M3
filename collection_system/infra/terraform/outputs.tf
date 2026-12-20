output "service_url" {
  value = local.service_url
}

output "media_bucket" {
  value = google_storage_bucket.media.name
}

output "build_service_account" {
  value = google_service_account.build.id
}

output "build_source_bucket" {
  value = google_storage_bucket.build_src.name
}

output "image_repository" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.app.repository_id}"
}
