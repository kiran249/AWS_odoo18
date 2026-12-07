#!/bin/bash

set -euo pipefail

NAMESPACE="odoo18"
DEPLOYMENT="odoo"
DB_NAME="test-db"

BACKUP_DIR="backups"

mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date +%Y%m%d-%H%M%S)

BACKUP_FILE="${BACKUP_DIR}/odoo-${BUILD_NUMBER}-${TIMESTAMP}-filestore.tar.gz"

echo "======================================"
echo "Starting Odoo Filestore Backup"
echo "======================================"

# Get Odoo pod
ODOO_POD=$(kubectl get pods \
    -n "$NAMESPACE" \
    -l app="$DEPLOYMENT" \
    -o jsonpath='{.items[0].metadata.name}')

if [ -z "$ODOO_POD" ]; then
    echo "ERROR: Odoo pod not found"
    exit 1
fi

echo "Odoo Pod: $ODOO_POD"

# Verify filestore
kubectl exec -n "$NAMESPACE" "$ODOO_POD" -- \
    test -d "/var/lib/odoo/filestore/$DB_NAME"

# Create filestore backup
kubectl exec -n "$NAMESPACE" "$ODOO_POD" -- \
    tar -czf - -C /var/lib/odoo/filestore "$DB_NAME" \
    > "$BACKUP_FILE"

# Verify archive
tar -tzf "$BACKUP_FILE" >/dev/null

if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: Filestore backup is empty"
    exit 1
fi

echo "Filestore backup completed:"
ls -lh "$BACKUP_FILE"

echo "======================================"
echo "Filestore Backup Successful"
echo "======================================"
