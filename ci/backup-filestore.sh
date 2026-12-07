#!/usr/bin/env bash

set -euo pipefail

NAMESPACE="odoo18"
DEPLOYMENT="odoo"
DB_NAME="test-db"
BACKUP_DIR="backups"

BUILD_NUMBER="${BUILD_NUMBER:-manual}"
TIMESTAMP="${BACKUP_TIMESTAMP:-$(date +%Y%m%d-%H%M%S)}"

BACKUP_FILE="${BACKUP_DIR}/odoo-${BUILD_NUMBER}-${TIMESTAMP}-filestore.tar.gz"

mkdir -p "$BACKUP_DIR"

echo "======================================"
echo "Starting Odoo Filestore Backup"
echo "======================================"

# Find a running Odoo pod
ODOO_POD=$(kubectl get pods \
    -n "$NAMESPACE" \
    -l app="$DEPLOYMENT" \
    --field-selector=status.phase=Running \
    -o jsonpath='{.items[0].metadata.name}')

if [ -z "$ODOO_POD" ]; then
    echo "ERROR: Running Odoo pod not found"
    exit 1
fi

echo "Odoo Pod: $ODOO_POD"
echo "Database: $DB_NAME"

# Verify filestore directory
kubectl exec -n "$NAMESPACE" "$ODOO_POD" -- \
    test -d "/var/lib/odoo/filestore/$DB_NAME"

# Create backup
kubectl exec -n "$NAMESPACE" "$ODOO_POD" -- \
    tar -czf - -C /var/lib/odoo/filestore "$DB_NAME" \
    > "$BACKUP_FILE"

# Verify archive
if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: Filestore backup is empty"
    exit 1
fi

tar -tzf "$BACKUP_FILE" >/dev/null

echo "Filestore backup completed successfully:"
ls -lh "$BACKUP_FILE"

echo "======================================"
