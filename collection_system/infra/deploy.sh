#!/bin/bash
# Redeploy the app after a code change: build on Cloud Build, roll out a new Cloud Run revision.
#   bash infra/deploy.sh
set -euo pipefail
PROJECT=${PROJECT:?set PROJECT to your Google Cloud project ID}
REGION=asia-northeast1
cd "$(dirname "$0")/.."
gcloud builds submit --project "$PROJECT" --region "$REGION" --config cloudbuild.yaml \
  --service-account "projects/$PROJECT/serviceAccounts/eval-web-build@$PROJECT.iam.gserviceaccount.com" \
  --gcs-source-staging-dir "gs://$PROJECT-build-src/source" .
