#!/usr/bin/env bash

set -euo pipefail

BACKUP_DIR="backups"
BUILD_NUMBER="${BUILD_NUMBER:-manual}"
TIMESTAMP="${BACKUP_TIMESTAMP:-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "$BACKUP_DIR"

BACKUP_FILE="${BACKUP_DIR}/odoo-${BUILD_NUMBER}-${TIMESTAMP}-addons.tar.gz"

echo "======================================"
echo "Starting Custom Addons Backup"
echo "======================================"

if [ ! -d "custom-addons" ]; then
    echo "ERROR: custom-addons directory not found"
    exit 1
fi

tar -czf "$BACKUP_FILE" \
    --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    -C . custom-addons

if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: Addons backup is empty"
    exit 1
fi

tar -tzf "$BACKUP_FILE" >/dev/null

echo "Custom addons backup completed:"
ls -lh "$BACKUP_FILE"

echo "======================================"
