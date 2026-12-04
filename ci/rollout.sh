#!/usr/bin/env bash
# Point the Odoo Deployment at the new image and wait for the rollout.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG K8S_NAMESPACE K8S_DEPLOYMENT K8S_CONTAINER

ns="${K8S_NAMESPACE}"
tag="$(image_tag)"

kubectl set image "deployment/${K8S_DEPLOYMENT}" "${K8S_CONTAINER}=${tag}" -n "${ns}" \
    || die "Failed to update the Odoo Deployment."
log "Odoo image set to ${tag}"

kubectl rollout status "deployment/${K8S_DEPLOYMENT}" -n "${ns}" --timeout=600s \
    || die "Odoo rollout failed."

kubectl get deployment "${K8S_DEPLOYMENT}" -n "${ns}"
kubectl get pods -n "${ns}" -o wide

deployed="$(kubectl get deployment "${K8S_DEPLOYMENT}" -n "${ns}" \
    -o "jsonpath={.spec.template.spec.containers[?(@.name==\"${K8S_CONTAINER}\")].image}")"
[[ "${deployed}" == "${tag}" ]] || die "Deployed image is ${deployed}, expected ${tag}."
log "Odoo Deployment verified: ${deployed}"
