#!/usr/bin/env bash
# Put one Odoo database, its filestore and the matching release back to the
# state of one backup folder on UAT-BACKUP-01.
#   RESTORE_BACKUP  folder name, e.g. 20270115-093012-odoo-backup-before-build-41
#   IMAGE           the release that belongs to it (version.txt in that folder)
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG RESTORE_BACKUP DB_NAME IMAGE

[[ "${RESTORE_BACKUP}" =~ ^[0-9]{8}-[0-9]{6}-[a-z0-9-]+$ ]] || die "RESTORE_BACKUP is not a backup folder name: ${RESTORE_BACKUP}"
job="odoo-restore-job"

backup_ip="$(kubectl get cronjob odoo-backup -n "${NS}" \
    -o 'jsonpath={.spec.jobTemplate.spec.template.spec.volumes[?(@.name=="backup")].nfs.server}')"
replicas="$(kubectl get deployment odoo -n "${NS}" -o 'jsonpath={.spec.replicas}')"
[[ "${replicas}" -gt 0 ]] || replicas=2

log "Stopping Odoo"
kubectl scale deployment odoo -n "${NS}" --replicas=0
kubectl wait --for=delete pod -l app=odoo -n "${NS}" --timeout=300s

log "Restoring ${DB_NAME} from ${RESTORE_BACKUP}"
kubectl delete job "${job}" -n "${NS}" --ignore-not-found=true --wait=true
sed -e "s|__IMAGE__|${IMAGE}|g" -e "s|__BACKUP__|${RESTORE_BACKUP}|g" \
    -e "s|__DB_NAME__|${DB_NAME}|g" -e "s|__BACKUP_IP__|${backup_ip}|g" \
    k8s/jobs/odoo-restore-job.yaml | kubectl apply -f -
if ! wait_for_job "${job}" 7300; then
    failed_check="$(kubectl get pods -n "${NS}" -l "job-name=${job}" \
        -o 'jsonpath={.items[0].status.initContainerStatuses[?(@.name=="check")].state.terminated.exitCode}')"
    if [[ "${failed_check}" != "0" ]]; then
        kubectl scale deployment odoo -n "${NS}" --replicas="${replicas}"
        die "The backup could not be read. Nothing was replaced; Odoo is starting again."
    fi
    die "The restore failed half-way. Odoo stays stopped so nobody works on half-restored data: fix the cause and run the restore again."
fi

log "Starting Odoo"
kubectl set image deployment/odoo -n "${NS}" "prepare=${IMAGE}" "odoo=${IMAGE}"
kubectl scale deployment odoo -n "${NS}" --replicas="${replicas}"
./ci/rollout.sh
log "Restore complete."
