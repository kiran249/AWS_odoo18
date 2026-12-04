#!/usr/bin/env bash
# Log in to Docker Hub (DOCKER_USER / DOCKER_TOKEN) and push both tags.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env DOCKER_IMAGE BUILD_NUMBER DOCKER_USER DOCKER_TOKEN

printf '%s' "${DOCKER_TOKEN}" | docker login --username "${DOCKER_USER}" --password-stdin \
    || die "Docker Hub authentication failed."

docker push "$(image_tag)"            || die "Build-number image push failed."
docker push "${DOCKER_IMAGE}:latest"  || die "Latest image push failed."

log "Docker images pushed successfully."
