#!/bin/bash
# Copy the call recordings from Cloud Storage to this server (e.g. the lab server).
#
#   bash backup_media.sh /data/roleplay           # default destination: ./roleplay_media
#
# - Only new or changed files are downloaded, so it can be run as often as you like (e.g. weekly from cron).
# - Files that Cloud Storage deletes after 360 days are KEPT here (no --delete-unmatched-destination-objects).
# - Test sessions (TEST01-S1 …, and TC01-S1 … of the test accounts) are skipped; INCLUDE_TEST=1 copies them too.
# Needs the Google Cloud CLI, signed in with an account that can read the bucket (gcloud auth login).
set -euo pipefail
DEST=${1:-./roleplay_media}
BUCKET=${BUCKET:?set BUCKET, e.g. gs://YOUR_MEDIA_BUCKET}
EXCLUDE=()
[ "${INCLUDE_TEST:-0}" = "1" ] || EXCLUDE=(--exclude '^(TEST|TC[0-9])')
mkdir -p "$DEST/sessions"
gcloud storage rsync --recursive "${EXCLUDE[@]}" "$BUCKET/sessions" "$DEST/sessions"
echo "$(date '+%F %T')  $(find "$DEST/sessions" -type f | wc -l) files, $(du -sh "$DEST/sessions" | cut -f1)" | tee -a "$DEST/backup.log"
