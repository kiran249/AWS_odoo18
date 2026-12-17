#!/usr/bin/env bash
# First-time creation (or re-apply) of the Odoo + PostgreSQL objects in k8s/.
#
# Usage:
#   POSTGRES_PASSWORD='...' ODOO_ADMIN_PASSWD='...' ./scripts/deploy-k8s.sh
# Without POSTGRES_PASSWORD / ODOO_ADMIN_PASSWD the placeholder values in
# k8s/secret.yaml and k8s/odoo-config.yaml are used (fine for a test box only).
# Later runs keep both: the Secret is never overwritten, and without
# ODOO_ADMIN_PASSWD the master password already in odoo-config is kept.
# Metabase is deployed too (set DEPLOY_METABASE=0 to skip); its Secret gets
# random values unless METABASE_DB_PASSWORD is given.
# A read-only streaming replica of PostgreSQL is deployed too (set
# DEPLOY_REPLICA=0 to skip); its replication password is random.
# Monitoring (Prometheus, Grafana, exporters) is deployed too (set
# DEPLOY_MONITORING=0 to skip); Grafana's admin password is random.
# Keycloak (single sign-on for Odoo, Grafana and WSO2) is deployed too (set
# DEPLOY_KEYCLOAK=0 to skip), and WSO2 API Manager (set DEPLOY_WSO2=0 to skip;
# it needs about 2 GB of RAM). Their passwords and client secrets are random.
# Headlamp, a web UI to see and manage the cluster (pods, nodes, deployments,
# services, logs, YAML editing), is deployed too (set DEPLOY_HEADLAMP=0 to
# skip); its login tokens are printed at the end.
# PUBLIC_HOST is the address browsers use to reach this server (default: its
# first IP address); it goes into the SSO redirect URLs and WSO2's config.
# DOMAIN (e.g. example.com) serves the apps by name through the NGINX Ingress
# Controller (install it first with scripts/install-nginx-ingress.sh):
#   http(s)://odoo.DOMAIN, metabase.DOMAIN, grafana.DOMAIN,
#   auth.DOMAIN (Keycloak), headlamp.DOMAIN, and WSO2 on apim.DOMAIN (portals) and
#   gateway.DOMAIN (API Gateway); WSO2 moves to those names on port 443 only
#   with HTTPS (below), otherwise it stays on https://apim.DOMAIN:30943.
# Override one name with ODOO_HOST, METABASE_HOST, GRAFANA_HOST,
# KEYCLOAK_HOST, HEADLAMP_HOST, WSO2_HOST or GATEWAY_HOST; HOST_SUFFIX=-uat turns every default name into
# odoo-uat.DOMAIN, metabase-uat.DOMAIN, and so on. Each name needs a DNS A record pointing at this
# server's public IP. Without DOMAIN, the NodePort URLs on PUBLIC_HOST are used.
# HTTPS with your own certificate: also give TLS_CERT and TLS_KEY (PEM files;
# TLS_CHAIN for a separate intermediate/CA bundle). The certificate must cover
# every host name above (a wildcard *.DOMAIN does). It is stored in the Secret
# TLS_SECRET (default site-tls), HTTP then redirects to HTTPS and all public
# URLs become https://. Later runs keep HTTPS while that Secret exists; run
# again with new files to replace the certificate, or with TLS=0 to go back to HTTP.
# Other existing Secrets are never overwritten, because PostgreSQL only reads the
# password when it first initialises its data folder.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
NS="odoo18"

log() { printf '==> %s\n' "$*"; }

if [[ -z "${KUBECONFIG:-}" && -r /etc/rancher/k3s/k3s.yaml ]]; then
    export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
fi
kubectl cluster-info >/dev/null

DEPLOY_KEYCLOAK="${DEPLOY_KEYCLOAK:-1}"
DEPLOY_WSO2="${DEPLOY_WSO2:-1}"
DEPLOY_MONITORING="${DEPLOY_MONITORING:-1}"
DEPLOY_HEADLAMP="${DEPLOY_HEADLAMP:-1}"
PUBLIC_HOST="${PUBLIC_HOST:-$(hostname -I | awk '{print $1}')}"
if [[ -z "${PUBLIC_HOST}" ]]; then
    echo "Could not work out this server's address; set PUBLIC_HOST." >&2
    exit 1
fi
DOMAIN="${DOMAIN:-}"
TLS_SECRET="${TLS_SECRET:-site-tls}"
TLS_ENABLED=0
# k3s's default pod network: Keycloak trusts X-Forwarded-* only from there.
POD_CIDR="${POD_CIDR:-10.42.0.0/16}"
if [[ -n "${TLS_CERT:-}" && -z "${DOMAIN}" ]]; then
    echo "TLS_CERT needs DOMAIN (the certificate is used by the Ingress rules)." >&2
    exit 1
fi
if [[ -n "${DOMAIN}" ]]; then
    # HOST_SUFFIX=-uat gives odoo-uat.DOMAIN, metabase-uat.DOMAIN, ...
    HOST_SUFFIX="${HOST_SUFFIX:-}"
    ODOO_HOST="${ODOO_HOST:-odoo${HOST_SUFFIX}.${DOMAIN}}"
    METABASE_HOST="${METABASE_HOST:-metabase${HOST_SUFFIX}.${DOMAIN}}"
    GRAFANA_HOST="${GRAFANA_HOST:-grafana${HOST_SUFFIX}.${DOMAIN}}"
    KEYCLOAK_HOST="${KEYCLOAK_HOST:-auth${HOST_SUFFIX}.${DOMAIN}}"
    HEADLAMP_HOST="${HEADLAMP_HOST:-headlamp${HOST_SUFFIX}.${DOMAIN}}"
    WSO2_HOST="${WSO2_HOST:-apim${HOST_SUFFIX}.${DOMAIN}}"
    GATEWAY_HOST="${GATEWAY_HOST:-gateway${HOST_SUFFIX}.${DOMAIN}}"
    if ! kubectl get ingressclass nginx >/dev/null 2>&1; then
        echo "DOMAIN is set but there is no IngressClass 'nginx'; run scripts/install-nginx-ingress.sh first." >&2
        exit 1
    fi
    if [[ "${TLS:-auto}" == "0" ]]; then
        TLS_ENABLED=0
    elif [[ -n "${TLS_CERT:-}" ]] || kubectl get secret "${TLS_SECRET}" -n "${NS}" >/dev/null 2>&1; then
        TLS_ENABLED=1
    fi
    if [[ "${TLS_ENABLED}" == "1" ]]; then
        SCHEME=https
    else
        SCHEME=http
    fi
    KEYCLOAK_URL="${SCHEME}://${KEYCLOAK_HOST}"
    ODOO_PUBLIC_URL="${SCHEME}://${ODOO_HOST}"
    METABASE_PUBLIC_URL="${SCHEME}://${METABASE_HOST}"
    GRAFANA_PUBLIC_URL="${SCHEME}://${GRAFANA_HOST}"
    HEADLAMP_PUBLIC_URL="${SCHEME}://${HEADLAMP_HOST}"
else
    WSO2_HOST="${PUBLIC_HOST}"
    KEYCLOAK_URL="http://${PUBLIC_HOST}:30180"
    ODOO_PUBLIC_URL="http://${PUBLIC_HOST}:30080"
    METABASE_PUBLIC_URL="http://${PUBLIC_HOST}:30300"
    GRAFANA_PUBLIC_URL="http://${PUBLIC_HOST}:30030"
    HEADLAMP_PUBLIC_URL="http://${PUBLIC_HOST}:30446"
fi
# WSO2 builds https:// URLs itself, so it goes behind the ingress only with
# HTTPS; otherwise its portals and gateway stay on their NodePorts.
if [[ -n "${DOMAIN}" && "${TLS_ENABLED}" == "1" ]]; then
    WSO2_VIA_INGRESS=1
    WSO2_PUBLIC_URL="https://${WSO2_HOST}"
    WSO2_PORTAL_PORT=443
    WSO2_GATEWAY_HTTPS_URL="https://${GATEWAY_HOST}"
else
    WSO2_VIA_INGRESS=0
    WSO2_PUBLIC_URL="https://${WSO2_HOST}:30943"
    WSO2_PORTAL_PORT=30943
    WSO2_GATEWAY_HTTPS_URL="https://${WSO2_HOST}:30243"
fi
# Server-to-server calls (Odoo, Grafana) go to the Service, not the NodePort.
KEYCLOAK_INTERNAL_URL="http://keycloak.${NS}.svc.cluster.local:8080"
KEYCLOAK_REALM="odoo"

# Print a Secret value (empty if it does not exist).
secret_value() {
    kubectl get secret "$2" -n "$1" -o "jsonpath={.data.$3}" 2>/dev/null | base64 -d
}

# The ConfigMaps' data before this run (empty on the first run): when it
# changes, the pods that read it are restarted.
configmap_data() {
    kubectl get configmap "$2" -n "$1" -o 'jsonpath={.data}' 2>/dev/null || true
}
OLD_SSO_CONFIG="$(configmap_data "${NS}" sso-config)"
OLD_ODOO_CONFIG="$(configmap_data "${NS}" odoo-config)"

# Restart a Deployment that already existed when its configuration changed.
restart_if_changed() {
    local old="$1" new="$2" deploy="$3"
    if [[ -n "${old}" && "${old}" != "${new}" ]] && kubectl get deployment "${deploy}" -n "${NS}" >/dev/null 2>&1; then
        echo "Configuration changed; restarting ${deploy}."
        kubectl rollout restart deployment "${deploy}" -n "${NS}"
    fi
}

# Keycloak imports the realm only on its first start. When the public URLs
# change later, point the existing clients at the new URLs with kcadm.
update_keycloak_clients() {
    local admin_pw
    admin_pw="$(secret_value "${NS}" keycloak-secret KC_BOOTSTRAP_ADMIN_PASSWORD)"
    # The password goes in on stdin, not on the command line.
    if ! printf '%s\n' "${admin_pw}" | kubectl exec -i -n "${NS}" deploy/keycloak -c keycloak -- env \
        ODOO_URL="${ODOO_PUBLIC_URL}" \
        GRAFANA_URL="${GRAFANA_PUBLIC_URL}" WSO2_URL="${WSO2_PUBLIC_URL}" \
        REALM="${KEYCLOAK_REALM}" sh -ec '
            IFS= read -r ADMIN_PW
            kc=/opt/keycloak/bin/kcadm.sh
            export HOME=/tmp
            $kc config credentials --server http://localhost:8080 --realm master \
                --user admin --password "$ADMIN_PW" >/dev/null
            id_of() { $kc get clients -r "$REALM" -q clientId="$1" --fields id --format csv --noquotes; }
            $kc update "clients/$(id_of odoo)" -r "$REALM" \
                -s "rootUrl=$ODOO_URL" \
                -s "redirectUris=[\"$ODOO_URL/auth_oauth/signin\"]" \
                -s "webOrigins=[\"$ODOO_URL\"]" \
                -s "attributes.\"post.logout.redirect.uris\"=$ODOO_URL/*"
            $kc update "clients/$(id_of grafana)" -r "$REALM" \
                -s "rootUrl=$GRAFANA_URL" \
                -s "redirectUris=[\"$GRAFANA_URL/login/generic_oauth\"]" \
                -s "webOrigins=[\"$GRAFANA_URL\"]" \
                -s "attributes.\"post.logout.redirect.uris\"=$GRAFANA_URL/*"
            $kc update "clients/$(id_of wso2-apim)" -r "$REALM" \
                -s "rootUrl=$WSO2_URL" \
                -s "redirectUris=[\"$WSO2_URL/*\"]" \
                -s "webOrigins=[\"$WSO2_URL\"]"
        '; then
        echo "WARNING: could not update the Keycloak clients (was the admin password changed?)." >&2
        echo "  In the Keycloak admin console, realm ${KEYCLOAK_REALM}, set the URLs of the clients" >&2
        echo "  odoo (${ODOO_PUBLIC_URL}), grafana (${GRAFANA_PUBLIC_URL}) and wso2-apim (${WSO2_PUBLIC_URL})." >&2
    fi
}

# Check TLS_CERT / TLS_KEY (/ TLS_CHAIN) and build the PEM bundle nginx serves:
# the certificate first, then the intermediates.
# Write certificate file $1 to $2 as PEM; accepts PEM (one or more
# certificates, e.g. a CA bundle) or a single binary DER certificate (.cer).
cert_to_pem() {
    if grep -q -- '-----BEGIN CERTIFICATE-----' "$1" 2>/dev/null; then
        openssl x509 -in "$1" -noout 2>/dev/null || return 1
        tr -d '\r' < "$1" > "$2"
    else
        openssl x509 -inform der -in "$1" -out "$2" 2>/dev/null
    fi
}

prepare_tls_files() {
    local host days
    TLS_DIR="$(mktemp -d)"
    trap 'rm -rf "${TLS_DIR}"' EXIT
    [[ -r "${TLS_CERT}" ]] || { echo "Cannot read TLS_CERT=${TLS_CERT}" >&2; exit 1; }
    [[ -r "${TLS_KEY:-}" ]] || { echo "Cannot read TLS_KEY=${TLS_KEY:-} (the private key file)" >&2; exit 1; }
    if ! cert_to_pem "${TLS_CERT}" "${TLS_DIR}/leaf.pem"; then
        echo "TLS_CERT=${TLS_CERT} is not a certificate (PEM or DER)." >&2
        exit 1
    fi
    LEAF="${TLS_DIR}/leaf.pem"
    if ! openssl pkey -in "${TLS_KEY}" -passin pass: -out "${TLS_DIR}/tls.key" 2>/dev/null; then
        echo "TLS_KEY is not a PEM private key, or it is protected by a passphrase. Remove it with:" >&2
        echo "  openssl pkey -in ${TLS_KEY} -out key-nopass.pem" >&2
        exit 1
    fi
    cat "${LEAF}" > "${TLS_DIR}/tls.crt"
    if [[ -n "${TLS_CHAIN:-}" ]]; then
        [[ -r "${TLS_CHAIN}" ]] || { echo "Cannot read TLS_CHAIN=${TLS_CHAIN}" >&2; exit 1; }
        if ! cert_to_pem "${TLS_CHAIN}" "${TLS_DIR}/chain.pem"; then
            echo "TLS_CHAIN=${TLS_CHAIN} is not a certificate (PEM or DER)." >&2
            exit 1
        fi
        printf '\n' >> "${TLS_DIR}/tls.crt"
        cat "${TLS_DIR}/chain.pem" >> "${TLS_DIR}/tls.crt"
        if ! openssl verify -partial_chain -CAfile "${TLS_DIR}/chain.pem" "${LEAF}" >/dev/null 2>&1; then
            echo "WARNING: the certificate was not issued by any certificate in TLS_CHAIN; check the intermediate file." >&2
        fi
    fi
    if [[ "$(openssl x509 -in "${LEAF}" -noout -pubkey | sha256sum)" != \
          "$(openssl pkey -in "${TLS_DIR}/tls.key" -pubout | sha256sum)" ]]; then
        echo "TLS_KEY does not belong to the certificate in TLS_CERT." >&2
        exit 1
    fi
    local hosts=("${ODOO_HOST}" "${METABASE_HOST}" "${GRAFANA_HOST}" "${KEYCLOAK_HOST}")
    [[ "${DEPLOY_WSO2}" == "1" ]] && hosts+=("${WSO2_HOST}" "${GATEWAY_HOST}")
    [[ "${DEPLOY_HEADLAMP}" == "1" ]] && hosts+=("${HEADLAMP_HOST}")
    for host in "${hosts[@]}"; do
        if ! openssl x509 -in "${LEAF}" -noout -checkhost "${host}" | grep -q 'does match'; then
            echo "The certificate does not cover ${host}. It covers:" >&2
            openssl x509 -in "${LEAF}" -noout -ext subjectAltName >&2 || true
            exit 1
        fi
    done
    if ! openssl x509 -in "${LEAF}" -noout -checkend 0 >/dev/null; then
        echo "The certificate in TLS_CERT has expired." >&2
        exit 1
    fi
    days=30
    if ! openssl x509 -in "${LEAF}" -noout -checkend $((days * 86400)) >/dev/null; then
        echo "WARNING: the certificate expires within ${days} days: $(openssl x509 -in "${LEAF}" -noout -enddate)" >&2
    fi
}

# Create or update the TLS Secret in a namespace (Secrets are per namespace).
# Without TLS_CERT the Secret in ${NS} is copied, so later runs keep HTTPS.
ensure_tls_secret() {
    local ns="$1"
    [[ "${TLS_ENABLED}" == "1" ]] || return 0
    if [[ -n "${TLS_CERT:-}" ]]; then
        kubectl create secret tls "${TLS_SECRET}" -n "${ns}" \
            --cert="${TLS_DIR}/tls.crt" --key="${TLS_DIR}/tls.key" \
            --dry-run=client -o yaml | kubectl apply -f -
    elif [[ "${ns}" != "${NS}" ]]; then
        kubectl get secret "${TLS_SECRET}" -n "${NS}" -o json \
            | jq --arg ns "${ns}" '{apiVersion, kind, type, data, metadata: {name: .metadata.name, namespace: $ns}}' \
            | kubectl apply -f -
    fi
}

# Apply an Ingress from k8s/ingress/, with its host placeholder filled in.
# With TLS, a tls section is added (spec is the last key in those files), and
# the controller then redirects HTTP to HTTPS for that host.
apply_ingress() {
    [[ -n "${DOMAIN}" ]] || return 0
    {
        sed "s/__$1__/$2/g" "k8s/ingress/$3"
        if [[ "${TLS_ENABLED}" == "1" ]]; then
            printf '  tls:\n    - hosts:\n        - "%s"\n      secretName: %s\n' "$2" "${TLS_SECRET}"
        fi
    } | kubectl apply -f -
}

log "Namespace"
kubectl apply -f k8s/namespace.yaml

if [[ "${TLS_ENABLED}" == "1" ]]; then
    log "TLS certificate (Secret ${TLS_SECRET})"
    if [[ -n "${TLS_CERT:-}" ]]; then
        prepare_tls_files
        openssl x509 -in "${LEAF}" -noout -subject -enddate
    else
        echo "Using the existing Secret ${TLS_SECRET}."
    fi
    ensure_tls_secret "${NS}"
fi

log "Database Secret"
if kubectl get secret odoo-db-secret -n "${NS}" >/dev/null 2>&1; then
    echo "Secret odoo-db-secret already exists; leaving it unchanged."
elif [[ -n "${POSTGRES_PASSWORD:-}" ]]; then
    kubectl create secret generic odoo-db-secret -n "${NS}" \
        --from-literal=POSTGRES_USER="${POSTGRES_USER:-odoo}" \
        --from-literal=POSTGRES_PASSWORD="${POSTGRES_PASSWORD}" \
        --from-literal=POSTGRES_DB=postgres
else
    echo "WARNING: POSTGRES_PASSWORD not set; using the placeholder in k8s/secret.yaml."
    kubectl apply -f k8s/secret.yaml
fi

log "Odoo ConfigMap"
if [[ -z "${ODOO_ADMIN_PASSWD:-}" ]]; then
    # On later runs keep the master password set by the first run, instead of
    # falling back to the placeholder.
    ODOO_ADMIN_PASSWD="$(kubectl get configmap odoo-config -n "${NS}" -o 'jsonpath={.data.odoo\.conf}' 2>/dev/null \
        | sed -n 's/^admin_passwd = //p' | head -n 1)"
    if [[ -n "${ODOO_ADMIN_PASSWD}" ]]; then
        echo "ODOO_ADMIN_PASSWD not set; keeping the master password already in ConfigMap odoo-config."
    fi
fi
if [[ -n "${ODOO_ADMIN_PASSWD:-}" ]]; then
    # Escape characters that are special in a sed replacement.
    escaped="$(printf '%s' "${ODOO_ADMIN_PASSWD}" | sed -e 's/[\/&|]/\\&/g')"
    sed -e "s|admin_passwd = .*|admin_passwd = ${escaped}|" k8s/odoo-config.yaml | kubectl apply -f -
else
    echo "WARNING: ODOO_ADMIN_PASSWD not set; using the placeholder in k8s/odoo-config.yaml."
    kubectl apply -f k8s/odoo-config.yaml
fi

log "Public URLs (ConfigMap sso-config, read by Odoo, Keycloak and the module jobs)"
sso_args=(
    --from-literal=PUBLIC_HOST="${PUBLIC_HOST}"
    --from-literal=ODOO_PUBLIC_URL="${ODOO_PUBLIC_URL}"
    --from-literal=GRAFANA_PUBLIC_URL="${GRAFANA_PUBLIC_URL}"
    --from-literal=WSO2_PUBLIC_URL="${WSO2_PUBLIC_URL}"
)
if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    # Only with Keycloak: these make tbip_keycloak_sso enable its login button.
    sso_args+=(
        --from-literal=KEYCLOAK_URL="${KEYCLOAK_URL}"
        --from-literal=KEYCLOAK_INTERNAL_URL="${KEYCLOAK_INTERNAL_URL}"
        --from-literal=KEYCLOAK_REALM="${KEYCLOAK_REALM}"
        --from-literal=KEYCLOAK_ODOO_CLIENT_ID=odoo
    )
    if [[ "${TLS_ENABLED}" == "1" ]]; then
        # HTTPS ends at nginx: Keycloak must read the original scheme and
        # client address from X-Forwarded-*, but only from pods (nginx).
        sso_args+=(
            --from-literal=KC_PROXY_HEADERS=xforwarded
            --from-literal=KC_PROXY_TRUSTED_ADDRESSES="${POD_CIDR}"
        )
    fi
fi
kubectl create configmap sso-config -n "${NS}" "${sso_args[@]}" \
    --dry-run=client -o yaml | kubectl apply -f -

NEW_SSO_CONFIG="$(configmap_data "${NS}" sso-config)"
NEW_ODOO_CONFIG="$(configmap_data "${NS}" odoo-config)"

log "PostgreSQL client authentication (pg_hba.conf)"
kubectl apply -f k8s/postgres-config.yaml

log "Persistent volumes"
kubectl apply -f k8s/postgres-pv.yaml
kubectl apply -f k8s/odoo-pv.yaml

log "PostgreSQL"
kubectl apply -f k8s/postgres.yaml
kubectl rollout status deployment/postgres -n "${NS}" --timeout=300s

if [[ "${DEPLOY_REPLICA:-1}" == "1" ]]; then
    log "PostgreSQL read replica"
    if ! kubectl get secret postgres-replication-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic postgres-replication-secret -n "${NS}" \
            --from-literal=REPL_PASSWORD="$(openssl rand -hex 24)"
    fi
    kubectl apply -f k8s/postgres-replica-pv.yaml
    kubectl apply -f k8s/postgres-replica.yaml
    # The first start copies the whole primary; allow time for that.
    kubectl rollout status deployment/postgres-replica -n "${NS}" --timeout=1800s
fi

if [[ "${DEPLOY_METABASE:-1}" == "1" ]]; then
    log "Metabase Secret"
    if kubectl get secret metabase-secret -n "${NS}" >/dev/null 2>&1; then
        echo "Secret metabase-secret already exists; leaving it unchanged."
    else
        kubectl create secret generic metabase-secret -n "${NS}" \
            --from-literal=MB_DB_PASS="${METABASE_DB_PASSWORD:-$(openssl rand -hex 24)}" \
            --from-literal=MB_ENCRYPTION_SECRET_KEY="$(openssl rand -base64 32)"
    fi
fi

log "Odoo"
# Keep the image Jenkins deployed (with the custom addons and their Python
# libraries); k8s/odoo.yaml only names the base image for a first deploy.
odoo_image="$(kubectl get deployment odoo -n "${NS}" \
    -o 'jsonpath={.spec.template.spec.containers[?(@.name=="odoo")].image}' 2>/dev/null || true)"
if [[ -n "${odoo_image}" ]]; then
    echo "Keeping the running Odoo image ${odoo_image}."
    sed -e "s|image: odoo:18.0  # app-image:.*|image: ${odoo_image}|" k8s/odoo.yaml | kubectl apply -f -
else
    kubectl apply -f k8s/odoo.yaml
fi
kubectl apply -f k8s/odoo-service.yaml
apply_ingress ODOO_HOST "${ODOO_HOST:-}" odoo-ingress.yaml
restart_if_changed "${OLD_SSO_CONFIG}${OLD_ODOO_CONFIG}" "${NEW_SSO_CONFIG}${NEW_ODOO_CONFIG}" odoo
kubectl rollout status deployment/odoo -n "${NS}" --timeout=600s

if [[ "${DEPLOY_METABASE:-1}" == "1" ]]; then
    log "Metabase (the first start runs migrations and can take several minutes)"
    kubectl apply -f k8s/metabase.yaml
    apply_ingress METABASE_HOST "${METABASE_HOST:-}" metabase-ingress.yaml
    kubectl rollout status deployment/metabase -n "${NS}" --timeout=900s
fi

if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    log "Keycloak (the first start creates its tables and imports the realm)"
    if ! kubectl get secret keycloak-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic keycloak-secret -n "${NS}" \
            --from-literal=KC_DB_PASSWORD="$(openssl rand -hex 24)" \
            --from-literal=KC_BOOTSTRAP_ADMIN_PASSWORD="${KEYCLOAK_ADMIN_PASSWORD:-$(openssl rand -hex 12)}" \
            --from-literal=GRAFANA_CLIENT_SECRET="$(openssl rand -hex 24)" \
            --from-literal=WSO2_CLIENT_SECRET="$(openssl rand -hex 24)"
    fi
    kubectl apply -f k8s/keycloak-realm.yaml
    kubectl apply -f k8s/keycloak.yaml
    apply_ingress KEYCLOAK_HOST "${KEYCLOAK_HOST:-}" keycloak-ingress.yaml
    restart_if_changed "${OLD_SSO_CONFIG}" "${NEW_SSO_CONFIG}" keycloak
    kubectl rollout status deployment/keycloak -n "${NS}" --timeout=900s
    if [[ -n "${OLD_SSO_CONFIG}" && "${OLD_SSO_CONFIG}" != "${NEW_SSO_CONFIG}" ]]; then
        log "Keycloak: pointing the existing clients at the new URLs"
        update_keycloak_clients
    fi
fi

if [[ "${DEPLOY_WSO2}" == "1" ]]; then
    log "WSO2 API Manager (the first start loads its schema; allow several minutes)"
    if ! kubectl get secret wso2-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic wso2-secret -n "${NS}" \
            --from-literal=WSO2_DB_PASSWORD="$(openssl rand -hex 24)" \
            --from-literal=WSO2_ADMIN_PASSWORD="${WSO2_ADMIN_PASSWORD:-$(openssl rand -hex 12)}"
    fi
    host_aliases="[]"
    if [[ "${WSO2_VIA_INGRESS}" == "1" ]]; then
        ingress_ip="$(kubectl get svc -n nginx-ingress \
            -o 'jsonpath={.items[?(@.spec.type=="LoadBalancer")].spec.clusterIP}' 2>/dev/null | awk '{print $1}')"
        if [[ -n "${ingress_ip}" ]]; then
            host_aliases="[{ip: \"${ingress_ip}\", hostnames: [\"${WSO2_HOST}\", \"${GATEWAY_HOST}\", \"${KEYCLOAK_HOST}\"]}]"
        fi
    fi
    wso2_manifest="$(sed -e "s|__PUBLIC_HOST__|${WSO2_HOST}|g" \
        -e "s|__HOST_ALIASES__|${host_aliases}|g" \
        -e "s|__PORTAL_PORT__|${WSO2_PORTAL_PORT}|g" \
        -e "s|__PORTAL_URL__|${WSO2_PUBLIC_URL}|g" \
        -e "s|__GATEWAY_HTTPS_URL__|${WSO2_GATEWAY_HTTPS_URL}|g" k8s/wso2-apim.yaml)"
    wso2_hash="$(printf '%s' "${wso2_manifest}" | sha256sum | cut -c1-16)"
    printf '%s\n' "${wso2_manifest}" \
        | sed "s/config-hash: \"initial\"/config-hash: \"${wso2_hash}\"/" \
        | kubectl apply -f -
    if [[ "${WSO2_VIA_INGRESS}" == "1" ]]; then
        apply_ingress WSO2_HOST "${WSO2_HOST}" wso2-portal-ingress.yaml
        apply_ingress GATEWAY_HOST "${GATEWAY_HOST}" wso2-gateway-ingress.yaml
    else
        kubectl delete ingress wso2-portal wso2-gateway -n "${NS}" --ignore-not-found
    fi
    kubectl rollout status deployment/wso2-apim -n "${NS}" --timeout=1800s
fi

if [[ "${DEPLOY_MONITORING}" == "1" ]]; then
    MON="monitoring"
    log "Monitoring: namespace and secrets"
    kubectl apply -f k8s/monitoring/namespace.yaml
    ensure_tls_secret "${MON}"
    if ! kubectl get secret monitoring-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic monitoring-secret -n "${NS}" \
            --from-literal=PG_MONITOR_PASSWORD="$(openssl rand -hex 24)"
    fi
    if ! kubectl get secret grafana-secret -n "${MON}" >/dev/null 2>&1; then
        kubectl create secret generic grafana-secret -n "${MON}" \
            --from-literal=GF_SECURITY_ADMIN_PASSWORD="$(openssl rand -hex 12)"
    fi

    log "Monitoring: PostgreSQL exporters"
    kubectl apply -f k8s/postgres-exporter.yaml

    log "Monitoring: Prometheus, node-exporter, kube-state-metrics, blackbox"
    kubectl apply -f k8s/monitoring/storage.yaml
    kubectl apply -f k8s/monitoring/prometheus-rbac.yaml
    kubectl apply -f k8s/monitoring/prometheus-config.yaml
    kubectl apply -f k8s/monitoring/node-exporter.yaml
    kubectl apply -f k8s/monitoring/kube-state-metrics.yaml
    kubectl apply -f k8s/monitoring/blackbox-exporter.yaml
    # The hash in the pod template restarts Prometheus only when its config changed.
    config_hash="$(sha256sum k8s/monitoring/prometheus-config.yaml | cut -c1-16)"
    sed "s/config-hash: \"initial\"/config-hash: \"${config_hash}\"/" k8s/monitoring/prometheus.yaml | kubectl apply -f -

    log "Monitoring: Grafana"
    if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
        # Grafana's Keycloak login. The client secret is copied from keycloak-secret.
        kc_realm_url="${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect"
        kc_internal_url="${KEYCLOAK_INTERNAL_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect"
        logout_return="$(printf '%s/login' "${GRAFANA_PUBLIC_URL}" | sed -e 's/:/%3A/g' -e 's|/|%2F|g')"
        kubectl create configmap grafana-sso -n "${MON}" \
            --from-literal=GF_SERVER_ROOT_URL="${GRAFANA_PUBLIC_URL}/" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ENABLED=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_NAME=Keycloak \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ALLOW_SIGN_UP=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_CLIENT_ID=grafana \
            --from-literal=GF_AUTH_GENERIC_OAUTH_SCOPES="openid email profile" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_USE_PKCE=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_AUTH_URL="${kc_realm_url}/auth" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_TOKEN_URL="${kc_internal_url}/token" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_API_URL="${kc_internal_url}/userinfo" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_LOGIN_ATTRIBUTE_PATH=preferred_username \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ROLE_ATTRIBUTE_PATH="contains(grafana_roles[*], 'admin') && 'Admin' || contains(grafana_roles[*], 'editor') && 'Editor' || 'Viewer'" \
            --from-literal=GF_AUTH_SIGNOUT_REDIRECT_URL="${kc_realm_url}/logout?client_id=grafana&post_logout_redirect_uri=${logout_return}" \
            --dry-run=client -o yaml | kubectl apply -f -
        kubectl create secret generic grafana-oauth-secret -n "${MON}" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET="$(secret_value "${NS}" keycloak-secret GRAFANA_CLIENT_SECRET)" \
            --dry-run=client -o yaml | kubectl apply -f -
    else
        kubectl delete configmap grafana-sso -n "${MON}" --ignore-not-found
        kubectl delete secret grafana-oauth-secret -n "${MON}" --ignore-not-found
    fi
    kubectl create configmap grafana-dashboards -n "${MON}" \
        --from-file=k8s/monitoring/dashboards --dry-run=client -o yaml | kubectl apply -f -
    # Also restart Grafana when its Keycloak settings change.
    dashboards_hash="$( { cat k8s/monitoring/dashboards/* k8s/monitoring/grafana.yaml
        kubectl get configmap grafana-sso -n "${MON}" -o jsonpath='{.data}' 2>/dev/null || true
        secret_value "${MON}" grafana-oauth-secret GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET || true
    } | sha256sum | cut -c1-16)"
    sed "s/dashboards-hash: \"initial\"/dashboards-hash: \"${dashboards_hash}\"/" k8s/monitoring/grafana.yaml | kubectl apply -f -
    apply_ingress GRAFANA_HOST "${GRAFANA_HOST:-}" grafana-ingress.yaml

    for d in prometheus kube-state-metrics blackbox-exporter grafana; do
        kubectl rollout status "deployment/${d}" -n "${MON}" --timeout=600s
    done
    kubectl rollout status daemonset/node-exporter -n "${MON}" --timeout=300s
    kubectl rollout status deployment/postgres-exporter -n "${NS}" --timeout=300s
    kubectl get pods -n "${MON}"
fi

if [[ "${DEPLOY_HEADLAMP}" == "1" ]]; then
    log "Headlamp (cluster web UI)"
    kubectl apply -f k8s/headlamp.yaml
    ensure_tls_secret headlamp
    apply_ingress HEADLAMP_HOST "${HEADLAMP_HOST:-}" headlamp-ingress.yaml
    kubectl rollout status deployment/headlamp -n headlamp --timeout=300s
fi

kubectl get pods,svc,pvc -n "${NS}"
log "Odoo is available at ${ODOO_PUBLIC_URL}"
[[ "${DEPLOY_METABASE:-1}" == "1" ]] && log "Metabase is available at ${METABASE_PUBLIC_URL}"
if [[ "${DEPLOY_MONITORING}" == "1" ]]; then
    log "Grafana is available at ${GRAFANA_PUBLIC_URL} (user admin; password:"
    log "  kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d)"
fi
if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    log "Keycloak is available at ${KEYCLOAK_URL}/admin (user admin; password:"
    log "  kubectl -n ${NS} get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d)"
    log "Install the Odoo module tbip_keycloak_sso to get the Keycloak login button in Odoo."
fi
if [[ "${DEPLOY_HEADLAMP}" == "1" ]]; then
    log "Headlamp is available at ${HEADLAMP_PUBLIC_URL}. Log in with a token:"
    log "  full control: kubectl -n headlamp get secret headlamp-admin-token -o jsonpath='{.data.token}' | base64 -d"
    log "  read only:    kubectl -n headlamp get secret headlamp-viewer-token -o jsonpath='{.data.token}' | base64 -d"
    if [[ -z "${DOMAIN}" || "${TLS_ENABLED}" != "1" ]]; then
        log "  WARNING: Headlamp is served over plain HTTP, so the token crosses the network unencrypted."
        log "  Use it only on a trusted network, or set DOMAIN with TLS_CERT/TLS_KEY for HTTPS."
    fi
fi
if [[ "${DEPLOY_WSO2}" == "1" ]]; then
    log "WSO2 API Manager is available at ${WSO2_PUBLIC_URL}/publisher and /devportal (user admin; password:"
    log "  kubectl -n ${NS} get secret wso2-secret -o jsonpath='{.data.WSO2_ADMIN_PASSWORD}' | base64 -d)"
fi
exit 0
