#!/usr/bin/env bash
# Build the image (Odoo + custom modules) and check the selected modules are in it.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env IMAGE IMAGE_VERSION MODULES

docker build --pull --build-arg "APP_VERSION=${IMAGE_VERSION}" -t "${IMAGE}" -f docker/Dockerfile .
log "Image built: ${IMAGE}"

IFS=',' read -r -a list <<<"$(normalised_modules)"
for module in "${list[@]}"; do
    docker run --rm --entrypoint test "${IMAGE}" -f "/mnt/extra-addons/${module}/__manifest__.py" \
        || die "Module ${module} is missing from the Docker image."
    log "Verified module in image: ${module}"
done
