#!/usr/bin/env bash
# Switch Odoo (and the backup, which saves the modules inside the image) to IMAGE.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG IMAGE

kubectl set image deployment/odoo -n "${NS}" "prepare=${IMAGE}" "odoo=${IMAGE}"
kubectl set image cronjob/odoo-backup -n "${NS}" "files=${IMAGE}"
kubectl rollout status deployment/odoo -n "${NS}" --timeout=900s \
    || die "The new Odoo pods did not become ready. The old ones keep running; see: kubectl -n ${NS} describe pods -l app=odoo"
kubectl get pods -n "${NS}" -l app=odoo -o wide
log "Odoo runs ${IMAGE}"
