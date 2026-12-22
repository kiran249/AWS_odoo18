#!/usr/bin/env bash
# Push the image to Harbor.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env IMAGE HARBOR_USER HARBOR_TOKEN

registry="${IMAGE%%/*}"
trap 'docker logout "${registry}" >/dev/null 2>&1 || true' EXIT
printf '%s' "${HARBOR_TOKEN}" | docker login "${registry}" --username "${HARBOR_USER}" --password-stdin
docker push "${IMAGE}"
log "Pushed ${IMAGE}"
