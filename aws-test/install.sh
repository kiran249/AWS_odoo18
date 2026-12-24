#!/usr/bin/env bash
# Install everything on the 12 AWS servers. Runs on the VPN server as "ubuntu":
#   ./aws-test/install.sh ~/key.pem
# It installs no custom modules: they are in the image, for the Apps menu.
# Safe to repeat: after an error, correct the cause and run it again.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
umask 077

log() { printf '\n######## [%s] %s\n' "$(date +%T)" "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
trap 'printf "\nERROR: stopped at line %s of install.sh. Correct the cause and run it again.\n" "${LINENO}" >&2' ERR
[[ ${EUID} -ne 0 ]] || die "Run it as ubuntu, without sudo."
key="${1:-}"
[[ -r "${key}" ]] || die "Use: $0 <the .pem file of the key pair>"
state="${HOME}/odoo-test"     # certificate authority, tokens, logs
mkdir -p "${state}/logs"
install -m 0600 "${key}" "${state}/key.pem"

ssh_options=(-i "${state}/key.pem" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10
             -o ServerAliveInterval=30 -o LogLevel=ERROR)
# Run a root shell script (from standard input) on a server.
on() { ssh "${ssh_options[@]}" "ubuntu@$1" "sudo bash -s"; }

log "Settings"
VPN_IP=10.20.0.10
LB_IP=10.20.0.11
token="$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')"
VPN_PUBLIC_IP="$(curl -fsS -H "X-aws-ec2-metadata-token: ${token}" http://169.254.169.254/latest/meta-data/public-ipv4)"
LB_PUBLIC_IP="$(on "${LB_IP}" <<'S'
token="$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')"
curl -fsS -H "X-aws-ec2-metadata-token: ${token}" http://169.254.169.254/latest/meta-data/public-ipv4
S
)"
[[ "${VPN_PUBLIC_IP}" =~ ^[0-9.]+$ && "${LB_PUBLIC_IP}" =~ ^[0-9.]+$ ]] || die "Cannot read the public addresses."
# The last value of a name counts.
{ cat uat.env.example
  cat <<ENV

# ---- AWS test environment (written by aws-test/install.sh) ----
OVERLAY=aws-test
HOST_SUFFIX=
DOMAIN=${LB_PUBLIC_IP}
LB_PUBLIC_IP=${LB_PUBLIC_IP}
VPN_PUBLIC_IP=${VPN_PUBLIC_IP}
CA_CERT=/usr/local/share/ca-certificates/odoo-test.crt
VPC_CIDR=10.20.0.0/20
VPN_IP=${VPN_IP}
LB_IP=${LB_IP}
CP01_IP=10.20.1.11
CP02_IP=10.20.1.12
CP03_IP=10.20.1.13
WK01_IP=10.20.1.21
WK02_IP=10.20.1.22
WK03_IP=10.20.1.23
RANCHER_IP=10.20.1.31
JENKINS_IP=10.20.1.32
HARBOR_IP=10.20.1.33
BACKUP_IP=10.20.1.34
ENV
} > uat.env
# shellcheck source=uat.env.example
source uat.env
servers=("${VPN_IP}" "${LB_IP}" "${CP01_IP}" "${CP02_IP}" "${CP03_IP}" "${WK01_IP}" "${WK02_IP}" "${WK03_IP}"
         "${RANCHER_IP}" "${JENKINS_IP}" "${HARBOR_IP}" "${BACKUP_IP}")

log "Certificate"
(
    cd "${state}"
    [[ -f ca.key ]] || openssl req -x509 -newkey rsa:3072 -nodes -days 1825 -subj "/CN=Odoo test CA" \
        -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign -keyout ca.key -out ca.crt
    names="IP:${LB_PUBLIC_IP},IP:${LB_IP},IP:${HARBOR_IP},IP:${RANCHER_IP}"
    if [[ "$(cat names 2>/dev/null)" != "${names}" ]]; then
        openssl req -newkey rsa:2048 -nodes -subj "/CN=Odoo test" -keyout server.key -out server.csr
        openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 800 -out server.crt \
            -extfile <(printf 'subjectAltName=%s\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n' "${names}")
        cat server.crt ca.crt > fullchain.pem
        echo "${names}" > names
    fi
)

log "Copy the files to the 12 servers"
tar -czf "${state}/files.tar.gz" --exclude=.git --exclude=./custom-addons --exclude=./docs .
tar -cf "${state}/tls.tar" -C "${state}" ca.crt fullchain.pem server.key
prepare() {
    local ip="$1" i
    for i in $(seq 30); do
        ssh "${ssh_options[@]}" "ubuntu@${ip}" true 2>/dev/null && break
        [[ "${i}" -lt 30 ]] || return 1
        sleep 10
    done
    scp -q "${ssh_options[@]}" "${state}/files.tar.gz" "${state}/tls.tar" "ubuntu@${ip}:"
    on "${ip}" <<'S'
set -Eeuo pipefail
cloud-init status --wait >/dev/null || true
mkdir -p /root/uat && tar -xzf /home/ubuntu/files.tar.gz -C /root/uat
install -d -m 0700 /root/tls && tar -xf /home/ubuntu/tls.tar -C /root/tls
rm -f /home/ubuntu/files.tar.gz /home/ubuntu/tls.tar
install -m 0644 /root/tls/ca.crt /usr/local/share/ca-certificates/odoo-test.crt
mv /root/tls/server.key /root/tls/privkey.pem
case "$(hostname -I)" in
    *10.20.0.11*|*10.20.1.33*|*10.20.1.31*) ;;
    *) rm -f /root/tls/privkey.pem ;;       # only the three that serve HTTPS
esac
update-ca-certificates >/dev/null
# A reserve on the small servers. Not on the workers (kubelet limits memory there).
if [[ "$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)" -lt 5000 && ! -e /swapfile ]]; then
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
# Ubuntu updates itself after the first boot; wait instead of failing on its lock.
echo 'DPkg::Lock::Timeout "600";' > /etc/apt/apt.conf.d/90-wait
for _ in $(seq 60); do curl -fsS -o /dev/null -m 5 https://github.com && exit 0; sleep 5; done
echo "No internet access" >&2; exit 1
S
}

# Run a command for several servers at the same time; stop if one fails.
declare -A jobs
start() {   # start <name> <address> <command>
    ( on "$2" <<<"set -e; cd /root/uat; $3" ) > "${state}/logs/$1.log" 2>&1 &
    jobs[$1]=$!
    echo "  $1 (log: ${state}/logs/$1.log)"
}
finish() {
    local name failed=0
    for name in "${!jobs[@]}"; do
        wait "${jobs[$name]}" || { failed=1; echo "FAILED: ${name}"; tail -n 25 "${state}/logs/${name}.log"; }
    done
    jobs=()
    [[ "${failed}" -eq 0 ]] || die "See the output above."
}
for ip in "${servers[@]}"; do
    prepare "${ip}" > "${state}/logs/prepare-${ip}.log" 2>&1 & jobs[prepare-${ip}]=$!
done
finish

log "VPN, load balancer, first control plane node; Harbor, Jenkins, Rancher, backup"
start vpn "${VPN_IP}" "./servers/vpn.sh"
start load-balancer "${LB_IP}" "./servers/load-balancer.sh"
start control-plane-1 "${CP01_IP}" "./servers/k8s-control-plane.sh CP01"
start backup "${BACKUP_IP}" "./servers/backup.sh"
start harbor "${HARBOR_IP}" "./servers/harbor.sh"
start jenkins "${JENKINS_IP}" "./servers/jenkins.sh"
start rancher "${RANCHER_IP}" "./servers/rancher.sh"
finish

k3s_token="$(on "${CP01_IP}" <<<'cat /var/lib/rancher/k3s/server/token')"
for n in 2 3; do    # one after the other: etcd takes one new member at a time
    log "Control plane node ${n}"
    ip_var="CP0${n}_IP"
    start "control-plane-${n}" "${!ip_var}" "K3S_TOKEN='${k3s_token}' ./servers/k8s-control-plane.sh CP0${n}"
    finish
done

log "Workers"
for n in 1 2 3; do
    ip_var="WK0${n}_IP"
    start "worker-${n}" "${!ip_var}" "K3S_TOKEN='${k3s_token}' ./servers/k8s-worker.sh WK0${n}"
done
finish

log "Harbor project and access for Jenkins"
harbor_admin="$(on "${HARBOR_IP}" <<<'cat /root/harbor-admin-password')"
harbor() { curl -sS --cacert "${state}/ca.crt" -u "admin:${harbor_admin}" -H 'Content-Type: application/json' "$@"; }
api="https://${HARBOR_IP}/api/v2.0"
for _ in $(seq 60); do harbor -f -o /dev/null "${api}/users/current" 2>/dev/null && break; sleep 5; done
harbor -f -o /dev/null "${api}/projects/odoo" 2>/dev/null \
    || harbor -f -X POST "${api}/projects" -d '{"project_name":"odoo","metadata":{"public":"false"}}'
if [[ ! -s "${state}/robot.json" ]]; then
    harbor -f -X POST "${api}/robots" -o "${state}/robot.new" -d '{"name":"jenkins","level":"project","duration":-1,
        "permissions":[{"kind":"project","namespace":"odoo","access":[
        {"resource":"repository","action":"push"},{"resource":"repository","action":"pull"}]}]}'
    mv "${state}/robot.new" "${state}/robot.json"
fi
robot_name="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["name"])' "${state}/robot.json")"
robot_secret="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["secret"])' "${state}/robot.json")"

log "Applications (the longest step)"
on "${CP01_IP}" <<<'cat /root/uat-kubeconfig.yaml' > "${state}/kubeconfig.yaml"
scp -q "${ssh_options[@]}" "${state}/kubeconfig.yaml" "ubuntu@${JENKINS_IP}:"
tar -czf - custom-addons | ssh "${ssh_options[@]}" "ubuntu@${JENKINS_IP}" "sudo tar -xzf - -C /root/uat"
on "${JENKINS_IP}" <<<'install -m 0600 /home/ubuntu/kubeconfig.yaml /root/uat-kubeconfig.yaml; rm /home/ubuntu/kubeconfig.yaml'
start applications "${JENKINS_IP}" "export KUBECONFIG=/root/uat-kubeconfig.yaml HARBOR_USERNAME='${robot_name}' HARBOR_PASSWORD='${robot_secret}'
./scripts/deploy.sh"
finish

log "Odoo image with the custom modules, and an empty database"
[[ -s "${state}/odoo-password" ]] || openssl rand -hex 8 > "${state}/odoo-password"
start odoo "${JENKINS_IP}" "export KUBECONFIG=/root/uat-kubeconfig.yaml HARBOR_USER='${robot_name}' HARBOR_TOKEN='${robot_secret}'
export ODOO_PASSWORD='$(cat "${state}/odoo-password")'
./aws-test/first-release.sh"
finish

log "Access"
if [[ ! -s "${state}/vpn-admin.conf" ]]; then
    # shellcheck disable=SC2024  # the file belongs to ubuntu, on purpose
    sudo ./servers/vpn.sh add-client admin > "${state}/vpn-admin.new"
    mv "${state}/vpn-admin.new" "${state}/vpn-admin.conf"
fi
on "${CP01_IP}" > "${state}/passwords.txt" <<S
secret() { kubectl -n "\$1" get secret "\$2" -o "jsonpath={.data.\$3}" | base64 -d; }
cat <<TXT
For everyone (the browser warns once per address: the certificate is self-made)
  Odoo              https://${LB_PUBLIC_IP}        admin / $(cat "${state}/odoo-password")
  Metabase          https://${LB_PUBLIC_IP}:3000   created at the first visit
  Keycloak login    https://${LB_PUBLIC_IP}:8443/realms/odoo/account
  WSO2 gateway      https://${LB_PUBLIC_IP}:8243

Only with the VPN
  Keycloak console  https://${LB_IP}:8443/admin       admin / \$(secret odoo18 keycloak-secret KC_BOOTSTRAP_ADMIN_PASSWORD)
  Grafana           https://${LB_IP}:3001             admin / \$(secret monitoring grafana-secret GF_SECURITY_ADMIN_PASSWORD)
  WSO2 portals      https://${LB_IP}:9443/publisher   admin / \$(secret odoo18 wso2-secret WSO2_ADMIN_PASSWORD)
  Harbor            https://${HARBOR_IP}             admin / ${harbor_admin}
  Rancher           https://${RANCHER_IP}             admin / see README, step 6
  Jenkins           http://${JENKINS_IP}:8080         see README, step 6

Metabase data source: PostgreSQL, host postgres-replica, port 5432, database odoo_test,
  user metabase, password \$(secret odoo18 metabase-secret MB_DB_PASS)
Harbor robot for Jenkins: ${robot_name/\$/\\\$}
  ${robot_secret}
TXT
S
cat "${state}/passwords.txt"
log "Finished. This list: ${state}/passwords.txt   VPN file: ${state}/vpn-admin.conf"
