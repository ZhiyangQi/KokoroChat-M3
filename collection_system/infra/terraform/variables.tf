variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "asia-northeast1" # Tokyo
}

variable "service_name" {
  type    = string
  default = "eval-web"
}

variable "media_retention_days" {
  description = "Recordings in Cloud Storage are deleted this many days after upload"
  type        = number
  default     = 360
}

variable "backup_retention_days" {
  description = "Daily Firestore backups are kept this many days"
  type        = number
  default     = 14
}

variable "max_instances" {
  type    = number
  default = 4
}

variable "initial_image" {
  description = "Placeholder image for the first apply; Cloud Build deploys the real one"
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "extra_origins" {
  description = "Additional web origins allowed to upload to the bucket (e.g. a custom domain)"
  type        = list(string)
  default     = []
}

variable "livekit_url" {
  description = "LiveKit Cloud project URL (wss://...). Empty hides the call feature."
  type        = string
  default     = ""
}

variable "livekit_secrets_ready" {
  description = "Set true after the three LiveKit secrets have a version (gcloud secrets versions add)"
  type        = bool
  default     = false
}

variable "process_job_name" {
  type    = string
  default = "eval-process"
}

variable "initial_job_image" {
  description = "Placeholder image for the first apply; Cloud Build deploys the real one"
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/job:latest"
}

