# shellcheck shell=bash
# Shared by the server scripts. Source it; do not run it.
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "Run as root (sudo)."
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ -r "${ROOT}/uat.env" ]] || die "uat.env not found: cp uat.env.example uat.env and fill it in."
# shellcheck source=uat.env.example
source "${ROOT}/uat.env"
HOST_SUFFIX="${HOST_SUFFIX:-}"

# Stop when the script runs on the wrong server: compare this server's
# addresses with the one in uat.env.
require_server() {   # require_server <variable name with the private address>
    local ip="${!1:-}"
    [[ -n "${ip}" ]] || die "$1 is empty in uat.env."
    [[ -n "$(interface_of "${ip}")" ]] \
        || die "This server does not have the address $1=${ip} from uat.env. Wrong server?"
}

# The network interface that has the given address.
interface_of() { ip -4 -o addr show | awk -v ip="$1" '!f && index($4, ip "/") == 1 {print $2; f=1}'; }

base_packages() {
    log "Base packages"
    apt-get update -y
    apt-get install -y ca-certificates curl openssl jq "$@"
}

# Server metrics for Prometheus on the Droplets outside the cluster, only on
# the private address.
node_exporter() {   # node_exporter <private address>
    log "Prometheus node exporter"
    apt-get install -y prometheus-node-exporter
    printf 'ARGS="--web.listen-address=%s:9100"\n' "$1" > /etc/default/prometheus-node-exporter
    systemctl enable prometheus-node-exporter
    systemctl restart prometheus-node-exporter
}

docker_engine() {
    log "Docker"
    apt-get install -y docker.io docker-buildx docker-compose-v2
    systemctl enable --now docker
}

helm_cli() {
    command -v helm >/dev/null && return
    log "Helm ${HELM_VERSION}"
    local tmp file="helm-${HELM_VERSION}-linux-amd64.tar.gz"
    tmp="$(mktemp -d)"
    curl -fsSL -o "${tmp}/${file}" "https://get.helm.sh/${file}"
    curl -fsSL -o "${tmp}/${file}.sha256sum" "https://get.helm.sh/${file}.sha256sum"
    (cd "${tmp}" && sha256sum -c "${file}.sha256sum")
    tar -xzf "${tmp}/${file}" -C "${tmp}"
    install -m 0755 "${tmp}/linux-amd64/helm" /usr/local/bin/helm
    rm -rf "${tmp}"
}

k3s_install() {   # k3s_install server|agent   (reads /etc/rancher/k3s/config.yaml)
    log "K3s ${K3S_VERSION} ($1)"
    curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="${K3S_VERSION}" sh -s - "$1"
}

# The name in a server's certificate and address: harbor-uat.<domain>, or in an
# environment without a domain (OVERLAY in uat.env) the server's address.
host_of() {   # host_of <name> <variable name with the address>
    if [[ -n "${OVERLAY:-}" ]]; then echo "${!2}"; else echo "$1${HOST_SUFFIX}.${DOMAIN}"; fi
}

# Attached volumes: DigitalOcean by name; AWS as disks without partitions
# (the system disk has some).
find_volumes() {
    find /dev/disk/by-id -name 'scsi-0DO_Volume_*' ! -name '*-part*' 2>/dev/null || true
    local disk
    while read -r disk; do
        if [[ "$(lsblk -nro NAME "${disk}" | wc -l)" -eq 1 ]]; then echo "${disk}"; fi
    done < <(lsblk -dnpo NAME,MODEL | awk '/Amazon Elastic Block Store/ {print $1}')
}

# Mount the block storage volume. It is formatted only when it is
# completely empty; an existing file system is mounted as it is.
mount_volume() {   # mount_volume <mount point>
    local target="$1" devices uuid
    if mountpoint -q "${target}"; then
        log "${target} is already mounted"
        return
    fi
    mapfile -t devices < <(find_volumes)
    [[ ${#devices[@]} -eq 1 ]] \
        || die "Expected one attached block storage volume, found ${#devices[@]}. Attach it in the console of the cloud provider first."
    log "Block storage ${devices[0]} on ${target}"
    if [[ -z "$(wipefs --noheadings "${devices[0]}")" ]]; then
        mkfs.ext4 -m 1 "${devices[0]}"
    fi
    uuid="$(blkid -s UUID -o value "${devices[0]}")"
    [[ -n "${uuid}" ]] || die "No file system on ${devices[0]}; check it by hand."
    mkdir -p "${target}"
    grep -q "${uuid}" /etc/fstab || echo "UUID=${uuid} ${target} ext4 defaults,nofail,discard 0 2" >> /etc/fstab
    mount "${target}"
}

require_certificate() {
    [[ -r "${TLS_CERT}" && -r "${TLS_KEY}" ]] || die "Copy the certificate to TLS_CERT=${TLS_CERT} and TLS_KEY=${TLS_KEY} on this server first."
    openssl x509 -in "${TLS_CERT}" -noout -checkend 0 >/dev/null || die "The certificate ${TLS_CERT} has expired."
    if [[ -n "${OVERLAY:-}" ]]; then
        [[ "$(openssl x509 -in "${TLS_CERT}" -noout -checkip "${LB_PUBLIC_IP}")" == *"does match"* ]] \
            || die "The certificate does not cover ${LB_PUBLIC_IP}."
        return
    fi
    [[ "$(openssl x509 -in "${TLS_CERT}" -noout -checkhost "odoo${HOST_SUFFIX}.${DOMAIN}")" == *"does match"* ]] \
        || die "The certificate does not cover odoo${HOST_SUFFIX}.${DOMAIN}: a wildcard certificate for *.${DOMAIN} is needed."
    [[ "$(openssl x509 -in "${TLS_CERT}" -noout -pubkey)" == "$(openssl pkey -in "${TLS_KEY}" -pubout)" ]] \
        || die "${TLS_KEY} does not belong to ${TLS_CERT}."
}
