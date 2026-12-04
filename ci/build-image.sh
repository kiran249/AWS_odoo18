#!/usr/bin/env bash
# Build the custom-addons image and verify the selected modules are inside it.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env DOCKER_IMAGE BUILD_NUMBER MODULES

tag="$(image_tag)"
docker build --pull -t "${tag}" -t "${DOCKER_IMAGE}:latest" -f docker/Dockerfile .
log "Image built: ${tag}"

IFS=',' read -r -a list <<<"$(normalised_modules)"
for module in "${list[@]}"; do
    docker run --rm --entrypoint test "${tag}" -f "/mnt/extra-addons/${module}/__manifest__.py" \
        || die "Module ${module} is missing from the Docker image."
    log "Verified module in image: ${module}"
done

log "Docker image verification passed."
