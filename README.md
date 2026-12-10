# Odoo 18 custom addons: Ubuntu server deployment

Custom modules (`custom-addons/`) are built into an image on top of `odoo:18.0`,
pushed to Docker Hub, and installed or upgraded on a single-node Kubernetes
cluster (k3s) by a Jenkins pipeline running on the same Ubuntu server.
PostgreSQL runs as a primary (used by Odoo) plus a read-only streaming replica
for reporting. Metabase runs alongside and reads Odoo data from the replica.

| Service | URL |
|---------|-----|
| Odoo | `http://<server-ip>:30080` |
| Metabase | `http://<server-ip>:30300` |
| Grafana (monitoring) | `http://<server-ip>:30030` |
| Keycloak (single sign-on) | `http://<server-ip>:30180/admin` |
| WSO2 API Manager | `https://<server-ip>:30943/publisher`, `/devportal`, `/admin` |
| WSO2 API Gateway | `https://<server-ip>:30243`, `http://<server-ip>:30280` |
| Jenkins | `http://<server-ip>:8080` |
| Rancher (Kubernetes GUI, optional) | `https://<server-ip>:30443` (see [Rancher](#rancher-kubernetes-gui)) |

With your own domain (see [Domain names](#domain-names-nginx-ingress-and-dreamhost-dns)),
Odoo, Metabase, Grafana and Keycloak are also served as `odoo.<domain>`,
`metabase.<domain>`, `grafana.<domain>` and `auth.<domain>`, and WSO2 as
`apim.<domain>` and `gateway.<domain>`, over HTTPS with your own certificate (see [HTTPS](#https-with-your-own-certificate)).

```
custom-addons/   Odoo modules (just_todo, tbip_one2many_searchable, dummy_test_module, tbip_metabase_api, tbip_keycloak_sso)
docker/          Dockerfile for the custom image
k8s/             Namespace, Secrets, ConfigMaps, volumes, PostgreSQL primary + replica, Odoo, Metabase,
                 Keycloak (+ realm), WSO2 API Manager, module Job
k8s/ingress/     NGINX Ingress Controller values and the Ingress rules (one per app)
k8s/monitoring/  Prometheus, Grafana, node-exporter, kube-state-metrics, blackbox; dashboards/
ci/              Bash steps the Jenkinsfile runs (also runnable by hand)
scripts/         Ubuntu server setup, first-time Kubernetes deployment, NGINX Ingress and Rancher installers
Jenkinsfile      Linux pipeline
```

## 1. Prepare the server (Ubuntu 22.04 or 24.04)

Minimum: 2 vCPU, 8 GB RAM, 40 GB disk (Metabase needs about 1.5 GB RAM, monitoring about 0.6 GB RAM and up to 8 GB disk).
With Keycloak (about 1 GB RAM) and WSO2 API Manager (2 to 3 GB RAM), plan for
4 vCPU and 16 GB RAM, or skip WSO2 with `DEPLOY_WSO2=0`.

```bash
git clone https://github.com/kiran249/odoo18-custom-addons.git
```

```bash
cd odoo18-custom-addons && sudo ./scripts/setup-ubuntu-server.sh
```

This installs Docker Engine, k3s (which provides `kubectl`, installed without
its default Traefik ingress), the NGINX Ingress Controller, Jenkins LTS with
Java 21, adds the `jenkins` user to the `docker` group, creates
`/var/lib/odoo18/{postgres,filestore}` and opens ports 8080, 30080, 30300, 30030, 30180, 30943, 30243 and 30280, plus 80 and 443, if `ufw`
is active. Skip a part with `INSTALL_DOCKER=0`, `INSTALL_K3S=0`,
`INSTALL_INGRESS=0` or `INSTALL_JENKINS=0` (for example if you already have a cluster).

## 2. Create PostgreSQL (primary + replica), Odoo and Metabase in Kubernetes (once)

```bash
sudo POSTGRES_PASSWORD='choose-a-strong-password' ODOO_ADMIN_PASSWD='choose-a-master-password' ./scripts/deploy-k8s.sh
```

Odoo is then at `http://<server-ip>:30080`. Create the database named
`test-db` (or change `DB_NAME` in the Jenkinsfile), or let the first `INSTALL`
run create it.

## Domain names (NGINX Ingress and DreamHost DNS)

To reach the apps as `http://odoo.example.com` instead of
`http://<server-ip>:30080`, the server runs the **NGINX Ingress Controller**
(the NGINX team's `nginx/kubernetes-ingress`, Helm chart
`oci://ghcr.io/nginx/charts/nginx-ingress`). k3s publishes it on ports 80 and
443 of the server's own IP address; it sends each request to the right app by
its host name, using the Ingress rules in `k8s/ingress/`.

The community `kubernetes/ingress-nginx` controller found in many tutorials was
retired in March 2026 and gets no more security fixes, so it is not used here.

**1. Install the controller** (done by `setup-ubuntu-server.sh` on new
servers; on an existing one, run it once):

```bash
sudo ./scripts/install-nginx-ingress.sh
```

It turns off k3s's built-in Traefik (it would hold ports 80 and 443), installs
Helm if missing, installs the controller into the namespace `nginx-ingress`
and opens ports 80 and 443 in `ufw`. Check that it holds the server's IP:

```bash
kubectl -n nginx-ingress get svc
```

The `EXTERNAL-IP` column shows the server's address. If the server is behind a
cloud firewall or a home router, also allow (or forward) TCP 80 and 443 to it.

**2. Add DNS records in DreamHost.** In the DreamHost panel open
**Websites → Manage Websites**, choose your domain, then **DNS settings** (or
**Domains → DNS** in older panels), and **Add Record** for each name, type
**A**, value = the server's public IP address (`curl -4 ifconfig.me` on the
server shows it):

| Name | Type | Value | Serves |
|------|------|-------|--------|
| `odoo` | A | `<server public IP>` | Odoo |
| `metabase` | A | `<server public IP>` | Metabase |
| `grafana` | A | `<server public IP>` | Grafana |
| `auth` | A | `<server public IP>` | Keycloak |
| `apim` | A | `<server public IP>` | WSO2 portals: `https://apim.<domain>` with HTTPS, otherwise `https://apim.<domain>:30943` |
| `gateway` | A | `<server public IP>` | WSO2 API Gateway, `https://gateway.<domain>` (only with HTTPS) |

The domain must use DreamHost's name servers for these records to take
effect. New records usually work within minutes; DreamHost says to allow up
to a few hours. Check with:

```bash
dig +short odoo.example.com
```

**3. Switch the apps to the names.** Run the deploy script again with your
domain (it keeps existing passwords and data):

```bash
sudo DOMAIN=example.com ./scripts/deploy-k8s.sh
```

This creates the Ingress rules, sets the public URLs that Odoo, Keycloak,
Grafana and WSO2 use for single sign-on to the new names, restarts the pods
whose settings changed, and updates the existing Keycloak clients' redirect
URLs. To use other names, set `ODOO_HOST`, `METABASE_HOST`, `GRAFANA_HOST`,
`KEYCLOAK_HOST`, `WSO2_HOST` or `GATEWAY_HOST`, e.g. `ODOO_HOST=erp.example.com` (or
`ODOO_HOST=example.com` for the bare domain; then the DNS record's name is
empty or `@`). For an environment suffix on every name, set
`HOST_SUFFIX=-uat`: `odoo-uat.example.com`, `metabase-uat.example.com`,
`grafana-uat.example.com`, `auth-uat.example.com`, `apim-uat.example.com`,
`gateway-uat.example.com` (DNS records `odoo-uat`, `metabase-uat`, and so on). If `tbip_keycloak_sso` is installed, run the pipeline with
**MODULES** = `tbip_keycloak_sso`, **ACTION** = `UPGRADE` so Odoo's Keycloak
login button uses the new address.

In **Metabase → Admin settings → General**, set **Site URL** to
`http://metabase.example.com`. Odoo's **Settings → Metabase Dashboard (API)**
can also use that URL, but the Odoo server then calls Metabase through the
public IP; if the server sits behind a router that does not loop such traffic
back, keep `http://<server-ip>:30300` there.

The NodePort addresses (`http://<server-ip>:30080` and so on) keep working.

Without a certificate the sites are plain HTTP and passwords travel
unencrypted: add HTTPS (next section) before using them over the internet.

### HTTPS with your own certificate

nginx needs the **certificate**, its **private key** (PEM, not protected by a
passphrase) and the **intermediate** certificate(s). Certificate files may be
PEM or binary DER (`.cer` from Windows); the script converts them. The
certificate authority's download (e.g. Sectigo: `yourdomain.cer`,
`OV intermediate.crt`, `OV CA Bundle.crt`, `Root R46.cer`) does **not**
contain the private key: it was created together with the CSR, on the machine
or tool that generated the CSR. Use the intermediate file as `TLS_CHAIN`; the
root certificate is not needed. The certificate must cover every name
used: a wildcard `*.example.com` covers `odoo.`, `metabase.`, `grafana.` and
`auth.example.com`; otherwise all four names must be in it.

Copy the files to the server (e.g. `/root/certs/`, readable by root only),
then:

```bash
sudo DOMAIN=example.com TLS_CERT=/root/certs/certificate.crt TLS_KEY=/root/certs/private.key TLS_CHAIN=/root/certs/ca_bundle.crt ./scripts/deploy-k8s.sh
```

Leave out `TLS_CHAIN` if `certificate.crt` already contains the whole chain
(several `-----BEGIN CERTIFICATE-----` blocks). The script checks that the key
belongs to the certificate, that the certificate covers each name and has not
expired, then:

- stores it in the Secret `site-tls` (namespaces `odoo18` and `monitoring`);
- adds it to every Ingress: `https://odoo.example.com` and so on, with
  `http://` redirected to `https://`;
- moves WSO2 behind the ingress with the same certificate: portals at
  `https://apim.example.com/publisher`, `/devportal`, `/admin`, `/carbon`,
  API Gateway at `https://gateway.example.com` (nginx talks to WSO2 over
  HTTPS inside the cluster). WSO2 is restarted with `proxyPort = 443`, so
  from then on use these names, not port 30943. The plain-HTTP gateway stays
  on `http://apim.example.com:30280`;
- switches the public and single sign-on URLs to `https://`, restarts Odoo,
  Keycloak and Grafana, updates the Keycloak clients, and has Keycloak read
  the original scheme and client address from nginx (`KC_PROXY_HEADERS`,
  trusted from the pod network `10.42.0.0/16` only; set `POD_CIDR` if yours
  differs).

Afterwards, run the pipeline with **MODULES** = `tbip_keycloak_sso`,
**ACTION** = `UPGRADE`, and set Metabase's **Site URL** to `https://…`.

Later runs of `deploy-k8s.sh` keep HTTPS as long as the Secret exists. To
**renew**, run the same command with the new files: nginx picks up the new
certificate without a restart. `TLS=0` goes back to plain HTTP (and WSO2 back
to its NodePorts and self-signed certificate).

With `DEPLOY_WSO2=1` (the default) the certificate must also cover the
`apim` and `gateway` names; a wildcard does.

Converting other formats to PEM:

```bash
# .pfx / .p12 (certificate + key in one file); prompts for its password
openssl pkcs12 -in site.pfx -clcerts -nokeys -out certificate.crt
openssl pkcs12 -in site.pfx -nocerts -nodes -out private.key
openssl pkcs12 -in site.pfx -cacerts -nokeys -out ca_bundle.crt
# private key with a passphrase
openssl pkey -in encrypted.key -out private.key
```

If the certificate was bought through DreamHost, the panel shows the
certificate, private key and intermediate certificate under the domain's
**SSL/TLS certificate** settings; paste each into its own file.

Check it from any computer:

```bash
curl -I https://odoo.example.com
```

```bash
openssl s_client -connect odoo.example.com:443 -servername odoo.example.com </dev/null | openssl x509 -noout -subject -issuer -enddate
```

## 3. Configure Jenkins

Open `http://<server-ip>:8080`, unlock it with
`sudo cat /var/lib/jenkins/secrets/initialAdminPassword`, and install the
plugins **Pipeline**, **Git**, **Credentials Binding** and **Timestamper**.

Add these credentials (Manage Jenkins → Credentials):

| ID | Kind | Value |
|----|------|-------|
| `github-credentials` | Username with password | GitHub user + personal access token |
| `dockerhub-credentials-new` | Username with password | Docker Hub user + access token |
| `kubeconfig-odoo` | Secret file | `/root/kubeconfig-odoo.yaml` (copied from k3s by the setup script) |

Create a **Pipeline** job → *Pipeline script from SCM* → Git → this repository,
branch `main`, script path `Jenkinsfile`. Run it once so Jenkins picks up the
`MODULES` and `ACTION` parameters.

## Pipeline stages

1. **Checkout** of `main`.
2. **Validate Modules**: names, folders and manifests of `MODULES`; `ACTION` is INSTALL or UPGRADE.
3. **Environment Check**: git, docker, kubectl and python3 on the agent.
4. **Build Docker Image** `rkiranreddy0296/odoo18-custom-addons:<build>` and `:latest`, and check each module is inside.
5. **Push Docker Image** to Docker Hub.
6. **Backup Database, Filestore and Addons** into `backups/` (archived with the build): `pg_dump -Fc` of `test-db`, a tarball of its filestore, the image Odoo is running and the addons inside it. The database and filestore parts are skipped when the database does not exist yet. See *Restore an earlier build*.
7. **Install / Upgrade Modules**: a Kubernetes Job (`k8s/odoo-module-job.yaml`) runs `odoo -i|-u <modules> --stop-after-init` with the new image and the Odoo filestore mounted; its logs are printed and the stage fails as soon as the Job fails.
8. **Update and Verify Odoo Deployment**: `kubectl set image` and wait for the rollout.

## Restore an earlier build (rollback)

Every pipeline run first saves the state **as it was before that run changed
anything**, into `backups/` (archived with the build):

| File | Content |
|------|---------|
| `odoo-<build>-<ts>-db.dump` | `pg_dump -Fc` of `test-db` |
| `odoo-<build>-<ts>-filestore.tar.gz` | filestore of `test-db` |
| `odoo-<build>-<ts>-image.txt` | image the Odoo Deployment was running |
| `odoo-<build>-<ts>-addons.tar.gz` | custom addons inside that image |

To undo build **N**, run the pipeline with **ACTION = RESTORE** and
**RESTORE_BUILD = N**. Example: build 12 upgraded a module and broke something,
so restore build 12 to get back the database, filestore and addons from just
before it ran.

The RESTORE run:

1. Copies build N's archived backups and checks them, and that the recorded
   image can still be pulled. If the image was deleted from Docker Hub, it
   rebuilds it from the addons archive as `...:restore-<this build>`.
2. Takes a fresh safety backup of the current state (archived with this run),
   so the restore itself can be undone by restoring this run's number.
3. Stops Odoo, drops and re-creates `test-db` from the dump, replaces the
   filestore, then starts Odoo on the recorded image and waits for it.

Nothing is changed if a check in step 1 fails. If something fails after the
database was dropped, Odoo is left stopped rather than running on half-restored
data. Fix the cause and run the restore again.

Metabase keeps working: its access to Odoo data is a role membership, not
per-table grants, so it survives the database being re-created.

Builds made before image recording was added have no `image.txt`, and their
addons archive holds that build's new code. For those, also set
**RESTORE_IMAGE** to the image that ran before, usually
`rkiranreddy0296/odoo18-custom-addons:<N-1>`.

Without Jenkins, put one build's backup files in a folder and run on the server:

```bash
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml RESTORE_DIR=/path/to/folder DOCKER_IMAGE=rkiranreddy0296/odoo18-custom-addons ./ci/restore.sh
```

## PostgreSQL primary and read replica

| Pod / Service | Role | Used by |
|---------------|------|---------|
| `postgres` | Primary: read/write | Odoo, the module Job, Metabase's own database, backups and restore |
| `postgres-replica` | Hot standby: read-only, streams every change from the primary | Reports and ad-hoc queries (Metabase data source) |

How it is set up:

- `k8s/postgres-config.yaml` holds `pg_hba.conf` for both servers: network
  logins and replication need a password (scram-sha-256). It is passed with
  `-c hba_file=...`, so it also applies to an existing data folder.
- The primary runs with `wal_level=replica`, `max_wal_senders=10`,
  `max_replication_slots=10`, `max_connections=300`, and
  `max_slot_wal_keep_size=2GB`.
- On every start, the replica's first init container creates or updates the
  `replicator` role and the physical replication slot `replica1` on the
  primary. The password is in the Secret `postgres-replication-secret`, which
  `scripts/deploy-k8s.sh` creates with a random value. A slot named
  `odoo_replica` from an earlier version is copied to `replica1` (keeping its
  position, so no WAL is lost) and then dropped.
- On its first start, the second init container copies the primary with
  `pg_basebackup` into `/var/lib/odoo18/postgres-replica`. On every start it
  rewrites `primary_conninfo` (with `application_name=pg_replica1`) and
  `primary_slot_name`, so a changed password is picked up. After that the
  replica streams changes continuously.
- The replica runs with `hot_standby_feedback=on`, so long report queries are
  not cancelled by cleanup on the primary, and the same `max_connections`
  (a standby must allow at least as many connections as its primary).

Check replication:

```bash
kubectl -n odoo18 exec deploy/postgres -- sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "SELECT application_name, state, sync_state, replay_lag FROM pg_stat_replication"'
```

Expect one row: `pg_replica1` with `state` = `streaming`.

Things to know:

- **No automatic failover.** If the primary is lost, Odoo is down until the
  primary is back. The replica holds an up-to-date copy that can be promoted
  by hand (`pg_ctl promote`).
- **Disk:** the replica is a second full copy of the database. The slot keeps
  WAL on the primary while the replica is offline, capped at 2 GB.
- **Re-seed the replica** if it has been offline longer than that cap allowed
  (its log then says the slot or WAL is missing). Empty its data folder and
  start it again; the init container copies the primary afresh:

  ```bash
  kubectl -n odoo18 scale deployment/postgres-replica --replicas=0
  ```
  ```bash
  sudo find /var/lib/odoo18/postgres-replica -mindepth 1 -delete
  ```
  ```bash
  kubectl -n odoo18 scale deployment/postgres-replica --replicas=1
  ```
- Backups and RESTORE work on the primary only. A restore's database drop and
  re-create replicates to the replica automatically.
- To skip the replica, run `scripts/deploy-k8s.sh` with `DEPLOY_REPLICA=0`.

## Metabase

Metabase (`k8s/metabase.yaml`) connects to the same PostgreSQL pod as Odoo,
through the `postgres` Service:

- Its own settings, questions and dashboards are stored in a separate database
  `metabase`, owned by a dedicated role `metabase`. An init container creates
  both on every start (safe to re-run). Odoo only lists databases owned by its
  own user, so `metabase` does not appear in Odoo's database selector.
- The `metabase` role is a member of `pg_read_all_data`: it can read every
  Odoo table (including ones added by later module installs) but cannot change
  them.
- Its password and encryption key are in the Secret `metabase-secret`, created
  by `scripts/deploy-k8s.sh` with random values. Do not change
  `MB_ENCRYPTION_SECRET_KEY` later: Metabase uses it to encrypt saved
  connection passwords.

To report on Odoo data, open Metabase, finish the setup wizard, then
**Admin → Databases → Add database → PostgreSQL**:

| Field | Value |
|-------|-------|
| Host | `postgres-replica` (read replica, keeps report load off Odoo's database), or `postgres` |
| Port | `5432` |
| Database name | `test-db` |
| Username | `metabase` |
| Password | output of the command below |

```bash
kubectl -n odoo18 get secret metabase-secret -o jsonpath='{.data.MB_DB_PASS}' | base64 -d; echo
```

To back up Metabase's own content:

```bash
kubectl -n odoo18 exec deploy/postgres -- sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d metabase -Fc' > metabase.dump
```

## Metabase dashboards inside Odoo (`tbip_metabase_api`)

This module adds a **Metabase Dashboards** app to Odoo: dashboards from
Metabase are shown in Odoo through signed (JWT) embedding, with per-dashboard
group access. It needs the Python library PyJWT, which `docker/Dockerfile`
installs (`python3-jwt`).

1. Install it with the pipeline: **MODULES** = `tbip_metabase_api`,
   **ACTION** = `INSTALL`.
2. In Metabase (Admin settings):
   - **Authentication → API keys**: create an API key.
   - **Embedding → Static embedding**: enable it and copy the embedding secret key.
3. In Odoo, **Settings → Metabase Dashboard (API)**:
   - **Metabase Site URL**: `http://<server-ip>:30300`. The same URL is used
     by the browser to show dashboards and by the Odoo server for API calls;
     the node's IP and NodePort work for both.
   - Paste the API key and the embedding secret key, then **Save**.
   - Click **Test Connection**, then **Sync Dashboards from Metabase**.
4. In Metabase, publish each dashboard for embedding: open the dashboard,
   **Share → Embed → Static embedding → Publish**. In Odoo, **Check Embedding
   Status** on the dashboard confirms it.

Users then open **Metabase Dashboards → My Dashboards**. Limit a dashboard to
some users with **Allowed Groups** under Configuration → Manage Dashboards.

## Monitoring (Prometheus and Grafana)

Deployed by `scripts/deploy-k8s.sh` into the namespace `monitoring` (skip with
`DEPLOY_MONITORING=0`).

| Component | What it measures |
|-----------|------------------|
| Prometheus | Stores all metrics (15 days, at most 8 GB, in `/var/lib/odoo18/prometheus`) and evaluates the alert rules |
| node-exporter | The server: CPU, memory, disk, network |
| cAdvisor (built into k3s) | CPU and memory of every container |
| kube-state-metrics | Pod status, restarts, deployments |
| postgres-exporter (primary and replica, namespace `odoo18`) | Connections, database sizes, transactions, replication state and lag |
| blackbox-exporter | Whether Odoo (`/web/health`, including its database), Metabase and Grafana answer, and how fast |
| Grafana | Dashboards, at `http://<server-ip>:30030` |

The PostgreSQL exporters log in as a dedicated `monitoring` role with the
built-in `pg_monitor` role: it can read statistics but not Odoo's data.

**Grafana login:** user `admin`, password from:

```bash
kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d; echo
```

The **Odoo stack overview** dashboard opens as the home page. Its sections:

- **Services:** Odoo, Metabase and PostgreSQL up/down, whether the replica is
  streaming, and its lag.
- **PostgreSQL:** connections, database sizes and transactions.
- **Server:** CPU, memory, disk and network.
- **Pods:** CPU and memory per pod, plus restarts.

It's provisioned from
`k8s/monitoring/dashboards/odoo-stack.json`, so edit that file (Grafana shows
it read-only) and re-run `deploy-k8s.sh`. For more detail you can also import
community dashboards in Grafana (**Dashboards → New → Import**), for example
ID `1860` (Node Exporter Full) and `9628` (PostgreSQL), choosing the
`Prometheus` data source.

**Alerts** (`alerts.yml` in `k8s/monitoring/prometheus-config.yaml`):

| Alert | Fires when |
|-------|------------|
| `OdooDown` | Odoo's `/web/health` check fails for 2 minutes |
| `MetabaseDown` | Metabase doesn't answer for 5 minutes |
| `PostgresDown` | The primary or replica is unreachable |
| `ReplicaNotStreaming` | The replica isn't connected |
| `ReplicaLagging` | The replica is more than 5 minutes behind |
| `ReplicationSlotWalNearLimit` | The replica's slot is close to its 2 GB WAL limit |
| `DiskAlmostFull` | Under 15% disk free |
| `MemoryAlmostFull` | Under 10% memory available |
| `PodRestarting` | A pod restarted more than twice in 30 minutes |
| `ScrapeTargetDown` | Prometheus can't scrape a target |

Firing alerts show in the dashboard's *Active alerts* panel and in Grafana
under **Alerting → Alert rules**. No notifications are sent yet; add a contact
point (email, Slack, Telegram, …) in Grafana, or an Alertmanager, to receive them.

Prometheus has no login, so it is only reachable inside the cluster. To open
its own UI:

```bash
kubectl -n monitoring port-forward svc/prometheus 9090:9090
```

Then browse to `http://localhost:9090`, and check **Status → Targets**: every target should be `UP`.

## Single sign-on (Keycloak)

`scripts/deploy-k8s.sh` deploys Keycloak 26 (skip with `DEPLOY_KEYCLOAK=0`) on
the same PostgreSQL pod, in its own database `keycloak` owned by the role
`keycloak`. On its first start it imports the realm **odoo** from
`k8s/keycloak-realm.yaml`, with three clients:

| Client | Used by | Notes |
|--------|---------|-------|
| `odoo` | Odoo (`tbip_keycloak_sso`) | Public client, implicit flow, redirect `http://<server-ip>:30080/auth_oauth/signin` |
| `grafana` | Grafana | Confidential; client roles `admin`, `editor`, `viewer` become Grafana roles |
| `wso2-apim` | WSO2 API Manager key manager | Confidential; its service account may manage clients |

The redirect URLs are built from `PUBLIC_HOST` (default: the server's first IP
address). Browsers must use that same address, so set it if you reach the
server by a host name:

```bash
sudo PUBLIC_HOST=odoo.example.lan ./scripts/deploy-k8s.sh
```

Keycloak imports the realm only once. When `PUBLIC_HOST` or `DOMAIN` changes
later, `deploy-k8s.sh` updates the clients' URLs with `kcadm.sh`, logging in as
the bootstrap `admin`. If that account is gone, it prints a warning; then edit
the URLs in the admin console (**Clients → … → Settings**).

Admin console: `http://<server-ip>:30180/admin`, user `admin`:

```bash
kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d
```

This bootstrap admin is meant to be temporary: create your own administrator in
the **master** realm, then delete `admin`. Self-registration in the **odoo**
realm is off; create users under **odoo → Users**, give each an e-mail address
and tick **Email verified**.

### Odoo

Install the module `tbip_keycloak_sso` (Jenkins: `ACTION=INSTALL`,
`MODULES=tbip_keycloak_sso`). It depends on Odoo's `auth_oauth`, creates the
provider **Keycloak** from the `sso-config` ConfigMap, and the login page
gets a **Log in with Keycloak** button.

- On the first Keycloak login, the account is linked to the Odoo user whose
  login or e-mail equals the Keycloak user's **verified** e-mail (exactly one
  match). Afterwards the link is by Keycloak user id, so a later e-mail change
  does not matter.
- Without a matching Odoo user the login is refused, unless Odoo's
  **Settings → Permissions → Customer Account: Free sign up** is on (then a
  portal user is created).
- Only tokens issued to the `odoo` client are accepted.
- The provider is refreshed from `sso-config` each time the module is
  upgraded; it can also be edited under **Settings → Users & Companies →
  OAuth Providers** (developer mode).

### Grafana

Grafana gets a **Sign in with Keycloak** button. Grafana users are created on
the first login. Give users the `grafana` client role `admin` or `editor`
in Keycloak (**Users → … → Role mapping → Assign role → Filter by clients**);
everyone else is a Viewer. The local `admin` login keeps working.

## WSO2 API Manager

`scripts/deploy-k8s.sh` deploys WSO2 API Manager 4.7.0 (all-in-one; skip with
`DEPLOY_WSO2=0`). It stores its data in two databases on the same PostgreSQL
pod, `wso2am_db` and `wso2shared_db`, owned by the role `wso2am`. The first
start loads WSO2's schema scripts from the image and takes several minutes;
watch it with `kubectl -n odoo18 logs -f deploy/wso2-apim`.

Below, `<wso2>` is the portals' address: `https://apim.<domain>` with your
own certificate ([HTTPS](#https-with-your-own-certificate)), otherwise
`https://<server-ip>:30943`.

| URL | What |
|-----|------|
| `<wso2>/publisher` | Create and publish APIs |
| `<wso2>/devportal` | Subscribe to APIs and get keys |
| `<wso2>/admin` | Key managers, throttling, settings |
| `<wso2>/carbon` | Users, roles, identity providers |
| `https://gateway.<domain>` (HTTPS) or `https://<server-ip>:30243`; `http://<server-ip>:30280` | API Gateway |

Without your own certificate, WSO2 uses its self-signed default, so browsers
warn once. User `admin`:

```bash
kubectl -n odoo18 get secret wso2-secret -o jsonpath='{.data.WSO2_ADMIN_PASSWORD}' | base64 -d
```

That password is set only when the admin account is first created; change it
later in the Carbon console, not in the Secret.

### Keycloak as key manager

So that applications get their OAuth tokens from Keycloak:

1. Get the client secret of `wso2-apim`:
   ```bash
   kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.WSO2_CLIENT_SECRET}' | base64 -d
   ```
2. In `<wso2>/admin`: **Key Managers → Add New Key Manager**,
   type **Keycloak**, name `Keycloak`.
3. **Well-known URL**:
   `http://keycloak.odoo18.svc.cluster.local:8080/realms/odoo/.well-known/openid-configuration`,
   then **Import**. Check that the issuer is Keycloak's public address, e.g.
   `https://auth.<domain>/realms/odoo` (or `http://<server-ip>:30180/realms/odoo`).
4. Under **Connector configurations**: client ID `wso2-apim` and the secret from step 1.
5. Save. In the Developer Portal, an application's **Production Keys** tab
   now lets you choose Keycloak.

### Portal login through Keycloak (optional)

WSO2 configures external login in its Carbon console:

1. `<wso2>/carbon` → **Identity Providers → Add**, name
   `Keycloak`, **Federated Authenticators → OAuth2/OpenID Connect**: enable,
   client ID `wso2-apim`, the secret above, authorize URL
   `<keycloak>/realms/odoo/protocol/openid-connect/auth` (`<keycloak>` =
   `https://auth.<domain>` or `http://<server-ip>:30180`),
   token URL `http://keycloak.odoo18.svc.cluster.local:8080/realms/odoo/protocol/openid-connect/token`,
   callback URL `<wso2>/commonauth`.
2. Log in to the Publisher and the Developer Portal once, so their service
   providers exist. Then **Service Providers → apim_publisher** (and
   **apim_devportal**) → **Local & Outbound Authentication** → **Federated
   Authentication** → `Keycloak`.
3. Give the Keycloak users a matching role in WSO2 (for example via a role
   claim mapping in the identity provider), or they can log in but not publish.

## Rancher (Kubernetes GUI)

[Rancher](https://www.rancher.com/) gives the k3s cluster a web console:
browse namespaces, pods, logs and events, open a shell in a pod or a
`kubectl` shell in the browser, edit Deployments, ConfigMaps and Secrets, and
scale or restart workloads. It is optional and installed separately, after the
NGINX Ingress Controller:

```bash
sudo ./scripts/install-rancher.sh                       # by IP: https://<server-ip>:30443
sudo DOMAIN=<your-domain> ./scripts/install-rancher.sh  # also https://rancher.<your-domain>
```

- **Address:** `https://<server-ip>:30443` (a NodePort, like the other
  services; `RANCHER_NODEPORT` changes it), with Rancher's own self-signed
  certificate, so the browser warns once. Set `PUBLIC_HOST` if the server's
  first IP is not the one you browse to. With `DOMAIN` it is also served as
  `https://rancher.<domain>` (`HOST_SUFFIX=-uat` gives `rancher-uat.<domain>`;
  `RANCHER_HOST` sets any name; add a DNS A record for it in DreamHost, as for
  the other apps). Without `DOMAIN` that name is
  `https://rancher.<server-ip>.sslip.io`, which resolves to the IP by itself.
  To move to your domain later, add the DNS record and run the script again
  with `DOMAIN`; it changes Rancher's name and its server URL.
- **Certificate:** if `deploy-k8s.sh` was run with `TLS_CERT` and that
  certificate covers the Rancher name (a wildcard `*.<domain>` does), it is
  reused; run `install-rancher.sh` again after renewing the certificate.
  Otherwise the script installs cert-manager and Rancher uses a self-signed
  certificate (the browser warns once). Force one with `RANCHER_TLS=site` or
  `RANCHER_TLS=self-signed`.
- **First login:** user `admin`, with the bootstrap password from the command
  below; Rancher then asks for a new password and the server URL (the one
  the script printed: `https://<server-ip>:30443`, or `https://rancher.<domain>`). This cluster is listed as **local**.

```bash
kubectl -n cattle-system get secret bootstrap-secret -o go-template='{{.data.bootstrapPassword|base64decode}}{{"\n"}}'
```

Rancher runs in namespace `cattle-system` (plus its own `cattle-*` and
`fleet-*` namespaces) and needs about 1-2 GB of RAM more, so watch memory on a
server that also runs WSO2. The script installs the latest stable charts; each
Rancher release supports a range of Kubernetes versions, so if Helm reports a
`kubeVersion` mismatch, pick a release from the Rancher support matrix that
covers your k3s version:

```bash
sudo DOMAIN=<your-domain> RANCHER_CHART_VERSION=<version> ./scripts/install-rancher.sh
```

Re-running the script upgrades Rancher in place. Anyone with Rancher's admin
login can change everything in the cluster, including reading every Secret, so
use a strong password and add other users with limited roles (**Users &
Authentication**). Keycloak can be added as a login provider there too
(**Auth Provider → Keycloak (OIDC)**, with a new client in the `odoo` realm).

To remove Rancher, use **Rancher's cleanup** rather than only deleting the Helm
release, because it leaves custom resources and namespaces behind:

```bash
helm uninstall rancher -n cattle-system
```

Then follow Rancher's "Removing Rancher" documentation (the
`rancher-cleanup` job) to delete the remaining `cattle-*` resources.

## Notes

- Archived backups are kept for every build. Delete old builds in Jenkins (or
  add a build discarder) when disk space runs low, but keep the ones you may
  want to roll back to.

- `k8s/secret.yaml` and `k8s/odoo-config.yaml` contain placeholder passwords.
  Pass real ones to `scripts/deploy-k8s.sh` instead of editing and committing them.
- The volumes are `hostPath` on the node, which suits a single server. For more
  than one node, use a storage class (k3s ships `local-path`) or network storage.
- If the Docker Hub repository is private, the cluster needs an image pull secret
  (`kubectl -n odoo18 create secret docker-registry ...`) referenced from the
  Odoo Deployment and the module Job.
