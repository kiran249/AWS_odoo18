#!/usr/bin/env bash
# Take a backup now: databases, filestore and custom modules to UAT-BACKUP-01.
# Runs the nightly backup (k8s/backup/backup-cronjob.yaml) as a one-off Job.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG BUILD_NUMBER

job="odoo-backup-before-build-${BUILD_NUMBER}"
kubectl delete job "${job}" -n "${NS}" --ignore-not-found=true --wait=true
kubectl create job "${job}" -n "${NS}" --from=cronjob/odoo-backup
wait_for_job "${job}" 10900 || die "The backup failed; nothing was changed. See the logs above."
log "The folder name after BACKUP COMPLETE is what a RESTORE needs."
