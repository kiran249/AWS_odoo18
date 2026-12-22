#!/usr/bin/env bash
# Check that Jenkins has the tools it needs and reaches the cluster.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG

for tool in docker kubectl python3; do
    command -v "${tool}" >/dev/null 2>&1 || die "${tool} is not installed on this server."
done
docker version --format 'Docker client {{.Client.Version}}, server {{.Server.Version}}' \
    || die "Docker is not reachable. Is the jenkins user in the docker group?"
kubectl get deployment odoo -n "${NS}" || die "No Odoo in the cluster: run scripts/deploy.sh first."
log "Environment checks passed."
