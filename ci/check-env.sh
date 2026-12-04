#!/usr/bin/env bash
# Check that the tools the pipeline needs are present on the Jenkins agent.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"

for tool in git docker kubectl python3; do
    command -v "${tool}" >/dev/null 2>&1 || die "${tool} is not installed on this agent."
done

git --version
docker version --format 'Docker client {{.Client.Version}}, server {{.Server.Version}}' \
    || die "Docker daemon is not reachable. Is the jenkins user in the docker group?"
kubectl version --client

log "Environment checks passed."
