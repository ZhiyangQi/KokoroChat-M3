# Evaluation web app on Google Cloud (everything in Tokyo, asia-northeast1)
#
#   Cloud Run          web app (scales to zero; container image deployed by Cloud Build)
#   Firestore          evaluation data (point-in-time recovery + daily backups, delete protection)
#   Cloud Storage      recordings (private; browser uploads/plays through signed URLs; deleted after N days)
#   Artifact Registry  container images
#   Service accounts   one for the app at runtime, one for Cloud Build deployments (least privilege)

terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
  backend "gcs" {} # bucket/prefix passed at `terraform init -backend-config=...`
}

provider "google" {
  project = var.project_id
  region  = var.region
}

data "google_project" "this" {}

locals {
  apis = [
    "run.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "firestore.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com", # signBlob for signed URLs
    "logging.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "serviceusage.googleapis.com",
    "secretmanager.googleapis.com",
  ]
  # Cloud Run's deterministic URL: https://SERVICE-PROJECT_NUMBER.REGION.run.app
  service_url = "https://${var.service_name}-${data.google_project.this.number}.${var.region}.run.app"
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}

# ---------------------------------------------------------------- Firestore
resource "google_firestore_database" "db" {
  name                              = "(default)"
  location_id                       = var.region
  type                              = "FIRESTORE_NATIVE"
  point_in_time_recovery_enablement = "POINT_IN_TIME_RECOVERY_ENABLED" # restore any minute of the last 7 days
  delete_protection_state           = "DELETE_PROTECTION_ENABLED"
  deletion_policy                   = "ABANDON" # `terraform destroy` never deletes the data
  depends_on                        = [google_project_service.apis]
}

resource "google_firestore_backup_schedule" "daily" {
  database  = google_firestore_database.db.name
  retention = "${var.backup_retention_days * 86400}s"
  daily_recurrence {}
}

# ---------------------------------------------------------------- Cloud Storage
resource "google_storage_bucket" "media" {
  name                        = "${var.project_id}-media"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  lifecycle_rule { # recordings are kept only while the time-point evaluation needs them
    condition { age = var.media_retention_days }
    action { type = "Delete" }
  }

  cors { # the browser uploads recordings straight to the bucket
    origin          = concat([local.service_url], var.extra_origins)
    method          = ["PUT", "GET", "HEAD"]
    response_header = ["Content-Type", "Content-Range", "Accept-Ranges", "Range"]
    max_age_seconds = 3600
  }
  depends_on = [google_project_service.apis]
}

resource "google_storage_bucket" "build_src" { # Cloud Build source uploads
  name                        = "${var.project_id}-build-src"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  lifecycle_rule {
    condition { age = 14 }
    action { type = "Delete" }
  }
}

# ---------------------------------------------------------------- Artifact Registry
resource "google_artifact_registry_repository" "app" {
  repository_id = "eval"
  location      = var.region
  format        = "DOCKER"
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions { keep_count = 5 }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition { older_than = "2592000s" }
  }
  depends_on = [google_project_service.apis]
}

# ---------------------------------------------------------------- service accounts
resource "google_service_account" "run" {
  account_id   = "eval-web-run"
  display_name = "Evaluation web app (Cloud Run runtime)"
}

resource "google_project_iam_member" "run_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.run.email}"
}

resource "google_project_iam_member" "run_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.run.email}"
}

resource "google_storage_bucket_iam_member" "run_media" {
  bucket = google_storage_bucket.media.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.run.email}"
}

resource "google_service_account_iam_member" "run_sign_self" { # sign URLs without a key file
  service_account_id = google_service_account.run.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${google_service_account.run.email}"
}

resource "google_service_account" "build" {
  account_id   = "eval-web-build"
  display_name = "Evaluation web app (Cloud Build deployer)"
}

resource "google_project_iam_member" "build_run" {
  project = var.project_id
  role    = "roles/run.developer"
  member  = "serviceAccount:${google_service_account.build.email}"
}

resource "google_project_iam_member" "build_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.build.email}"
}

resource "google_artifact_registry_repository_iam_member" "build_push" {
  location   = google_artifact_registry_repository.app.location
  repository = google_artifact_registry_repository.app.name
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.build.email}"
}

resource "google_storage_bucket_iam_member" "build_src" {
  bucket = google_storage_bucket.build_src.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.build.email}"
}

resource "google_service_account_iam_member" "build_acts_as_run" { # deploy revisions that run as eval-web-run
  service_account_id = google_service_account.run.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.build.email}"
}

# ---------------------------------------------------------------- online calls (LiveKit)
# Secret values are added with `gcloud secrets versions add` so they never appear in Terraform state.
locals {
  livekit_secrets = {
    LIVEKIT_API_KEY        = "livekit-api-key"
    LIVEKIT_API_SECRET     = "livekit-api-secret"
    LIVEKIT_EGRESS_GCP_KEY = "livekit-egress-key"
  }
}

resource "google_secret_manager_secret" "livekit" {
  for_each  = toset(values(local.livekit_secrets))
  secret_id = each.value
  replication {
    user_managed {
      replicas { location = var.region }
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret" "openai" { # speech recognition for the ① transcript (processing job only)
  secret_id = "openai-api-key"
  replication {
    user_managed {
      replicas { location = var.region }
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "run_reads_openai" {
  secret_id = google_secret_manager_secret.openai.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

# Key for the encrypted copies of passwords (researchers can look them up on the account page). The value is added
# with `gcloud secrets versions add`, so it never appears in Terraform state.
resource "google_secret_manager_secret" "data_key" {
  secret_id = "app-data-key"
  replication {
    user_managed {
      replicas { location = var.region }
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "run_reads_data_key" {
  secret_id = google_secret_manager_secret.data_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

resource "google_secret_manager_secret_iam_member" "run_reads_livekit" {
  for_each  = google_secret_manager_secret.livekit
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

# LiveKit's recorder uploads with this account's key: it can only create objects under sessions/
resource "google_service_account" "egress" {
  account_id   = "livekit-egress"
  display_name = "LiveKit recording upload (write-only)"
}

resource "google_storage_bucket_iam_member" "egress_write" {
  bucket = google_storage_bucket.media.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.egress.email}"
  condition {
    title      = "session-recordings-only"
    expression = "resource.name.startsWith(\"projects/_/buckets/${google_storage_bucket.media.name}/objects/sessions/\")"
  }
}

# ---------------------------------------------------------------- Cloud Run
resource "google_cloud_run_v2_service" "web" {
  name                = var.service_name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.run.email
    max_instance_request_concurrency = 40
    timeout                          = "300s"
    scaling {
      min_instance_count = 0
      max_instance_count = var.max_instances
    }
    containers {
      image = var.initial_image # replaced by Cloud Build on every deploy
      resources {
        limits   = { cpu = "1", memory = "512Mi" }
        cpu_idle = true
      }
      env {
        name  = "EVAL_BACKEND"
        value = "firestore"
      }
      env {
        name  = "EVAL_STORAGE"
        value = "gcs"
      }
      env {
        name  = "EVAL_BUCKET"
        value = google_storage_bucket.media.name
      }
      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "EVAL_COOKIE_SECURE"
        value = "1"
      }
      env {
        name  = "EVAL_ASR"
        value = "none"
      }
      env {
        name  = "LIVEKIT_URL"
        value = var.livekit_url
      }
      env {
        name  = "EVAL_PROCESS_JOB"
        value = var.process_job_name
      }
      env {
        name  = "EVAL_DATA_KEY_SECRET"
        value = google_secret_manager_secret.data_key.secret_id
      }
      env {
        name  = "EVAL_REGION"
        value = var.region
      }
      dynamic "env" {
        for_each = var.livekit_secrets_ready ? local.livekit_secrets : {}
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].containers[0].image, client, client_version]
  }
  depends_on = [google_project_service.apis, google_firestore_database.db, google_secret_manager_secret_iam_member.run_reads_livekit]
}

resource "google_cloud_run_v2_service_iam_member" "public" { # the app has its own login (personal links)
  name     = google_cloud_run_v2_service.web.name
  location = google_cloud_run_v2_service.web.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# ---------------------------------------------------------------- processing job (call recordings → ① video + transcript)
# Started by the web app (Cloud Run Admin API, args: process-live <session>) when a call has ended.
# Same image as the web app; Cloud Build updates its image on every deploy.
resource "google_cloud_run_v2_job" "process" {
  name                = var.process_job_name
  location            = var.region
  deletion_protection = false

  template {
    task_count  = 1
    parallelism = 1
    template {
      service_account = google_service_account.run.email
      timeout         = "3600s"
      max_retries     = 0
      containers {
        image   = var.initial_job_image # replaced by Cloud Build
        command = ["python", "-m", "app.worker"]
        resources {
          limits = { cpu = "8", memory = "16Gi" } # ffmpeg + VAD; temporary files live in memory
        }
        env {
          name  = "EVAL_BACKEND"
          value = "firestore"
        }
        env {
          name  = "EVAL_STORAGE"
          value = "gcs"
        }
        env {
          name  = "EVAL_BUCKET"
          value = google_storage_bucket.media.name
        }
        env {
          name  = "GOOGLE_CLOUD_PROJECT"
          value = var.project_id
        }
        env {
          name  = "LIVEKIT_URL"
          value = var.livekit_url
        }
        dynamic "env" {
          for_each = var.livekit_secrets_ready ? { LIVEKIT_API_KEY = "livekit-api-key", LIVEKIT_API_SECRET = "livekit-api-secret" } : {}
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value
                version = "latest"
              }
            }
          }
        }
        env { # the job reads the OpenAI key from Secret Manager (openai-api-key) when it needs it
          name  = "EVAL_OPENAI_SECRET"
          value = google_secret_manager_secret.openai.secret_id
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image, client, client_version]
  }
  depends_on = [google_project_service.apis, google_secret_manager_secret_iam_member.run_reads_openai,
  google_secret_manager_secret_iam_member.run_reads_livekit]
}

resource "google_cloud_run_v2_job_iam_member" "run_starts_process" { # the web app starts executions with args
  name     = google_cloud_run_v2_job.process.name
  location = google_cloud_run_v2_job.process.location
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = "serviceAccount:${google_service_account.run.email}"
}
