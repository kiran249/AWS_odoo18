#!/usr/bin/env bash
# UAT-BACKUP-01: keeps the backups on the 500 GiB block storage volume and
# offers them to the three workers over NFS (private network only).
source "$(dirname "$0")/lib.sh"
require_server BACKUP_IP

base_packages nfs-kernel-server
mount_volume /backup

log "NFS export for the workers"
id uatbackup >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin uatbackup
chown uatbackup:uatbackup /backup
chmod 0700 /backup
# Whatever user a pod runs as, the files belong to uatbackup.
options="rw,sync,no_subtree_check,all_squash,anonuid=$(id -u uatbackup),anongid=$(id -g uatbackup)"
install -d /etc/exports.d
echo "/backup ${WK01_IP}(${options}) ${WK02_IP}(${options}) ${WK03_IP}(${options})" > /etc/exports.d/uat.exports
systemctl enable --now nfs-kernel-server
exportfs -ra
exportfs -v
node_exporter "${BACKUP_IP}"
log "Done"
