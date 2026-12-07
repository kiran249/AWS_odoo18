#!/usr/bin/env bash

set -euo pipefail

: "${DOCKER_USER:?ERROR: DOCKER_USER is not set}"
: "${DOCKER_TOKEN:?ERROR: DOCKER_TOKEN is not set}"

IMAGE="${DOCKER_IMAGE:?ERROR: DOCKER_IMAGE is not set}"
TAG="${BUILD_NUMBER:?ERROR: BUILD_NUMBER is not set}"

echo "Logging in to Docker Hub..."

echo "$DOCKER_TOKEN" | docker login \
    -u "$DOCKER_USER" \
    --password-stdin

echo "Pushing Docker image..."

docker push "${IMAGE}:${TAG}"
docker push "${IMAGE}:latest"

echo "Docker image push completed successfully."
