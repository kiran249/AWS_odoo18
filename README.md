# Odoo 18 custom addons on a single Ubuntu server

This repository holds custom Odoo 18 modules and everything needed to run them
on **one Ubuntu server**:

- **Odoo 18** with the modules in `custom-addons/`, running in a single-node
  Kubernetes cluster (**k3s**).
- **Jenkins** (on the same server) builds a Docker image with the modules,
  pushes it to Docker Hub, backs up the database, then installs or upgrades the
  modules. Every run can be rolled back.
- **PostgreSQL**: a primary (used by Odoo) plus a read-only replica (for reports).
- Optional extras, all deployed by the same script: **Metabase** (reports),
  **Prometheus + Grafana** (monitoring), **Keycloak** (single sign-on),
  **WSO2 API Manager**, and **Rancher** (a web GUI for Kubernetes).

```
             Developer                                   Browser
                 │ git push                                  │
                 ▼                                           ▼
 GitHub ──► Jenkins ──build/push──► Docker Hub     NodePorts (30080, …) or
             │                         │           NGINX Ingress (80/443, by domain name)
             │ backup, install/upgrade │ pull                │
             ▼                         ▼                     ▼
 ┌────────────────────────── k3s (namespace odoo18) ─────────────────────────┐
 │  Odoo ───► PostgreSQL primary ──streams──► PostgreSQL replica ◄── Metabase │
 │  Keycloak, WSO2 API Manager            (namespace monitoring: Prometheus,  │
 │                                          Grafana, exporters)               │
 └────────────────────────────────────────────────────────────────────────────┘
```

## Contents

1. [Quick start](#quick-start)
2. [Repository layout](#repository-layout)
3. [Services, URLs and logins](#services-urls-and-logins)
4. [Step 1: Prepare the server](#step-1-prepare-the-server)
5. [Step 2: Deploy everything to Kubernetes](#step-2-deploy-everything-to-kubernetes)
6. [Step 3: Set up Jenkins](#step-3-set-up-jenkins)
7. [Step 4: Install or upgrade modules (the pipeline)](#step-4-install-or-upgrade-modules-the-pipeline)
8. [Roll back a build (RESTORE)](#roll-back-a-build-restore)
9. [Optional: your own domain names](#optional-your-own-domain-names)
10. [Optional: HTTPS with your own certificate](#optional-https-with-your-own-certificate)
11. Components:
    [PostgreSQL replica](#postgresql-primary-and-read-replica) ·
    [Metabase](#metabase) ·
    [Metabase dashboards in Odoo](#metabase-dashboards-inside-odoo-tbip_metabase_api) ·
    [Monitoring](#monitoring-prometheus-and-grafana) ·
    [Headlamp](#headlamp-kubernetes-web-ui) ·
    [Keycloak](#single-sign-on-keycloak) ·
    [WSO2](#wso2-api-manager) ·
    [Rancher](#rancher-kubernetes-gui)
12. [Custom modules](#custom-modules)
13. [deploy-k8s.sh settings reference](#deploy-k8ssh-settings-reference)
14. [Troubleshooting and notes](#troubleshooting-and-notes)

---

## Quick start

On a fresh Ubuntu 22.04 / 24.04 server, as a user with `sudo`:

```bash
git clone https://github.com/kiran249/odoo18-custom-addons.git
```

```bash
cd odoo18-custom-addons && sudo ./scripts/setup-ubuntu-server.sh
```

```bash
sudo POSTGRES_PASSWORD='choose-a-strong-password' ODOO_ADMIN_PASSWD='choose-a-master-password' ./scripts/deploy-k8s.sh
```

Then:

1. Open Jenkins at `http://<server-ip>:8080`, add three credentials and a
   pipeline job ([Step 3](#step-3-set-up-jenkins)).
2. Run the job with **ACTION** = `INSTALL` and **MODULES** = the modules you
   want, e.g. `dummy_test_module` ([Step 4](#step-4-install-or-upgrade-modules-the-pipeline)).
3. Open Odoo at `http://<server-ip>:30080`, database `ifmis-demo-test`.

Optional afterwards: [domain names](#optional-your-own-domain-names),
[HTTPS](#optional-https-with-your-own-certificate),
[Rancher](#rancher-kubernetes-gui).

## Repository layout

```
custom-addons/   The Odoo modules (see "Custom modules")
docker/          Dockerfile: odoo:18.0 + custom-addons/ + Python libraries they need
k8s/             Kubernetes manifests: namespace, Secrets, ConfigMaps, volumes,
                 PostgreSQL primary + replica, Odoo, Metabase, Keycloak (+ realm),
                 WSO2 API Manager, Headlamp (cluster web UI), and the module
                 install Job template
k8s/ingress/     NGINX Ingress Controller settings and one Ingress rule per app
k8s/monitoring/  Prometheus, Grafana, node-exporter, kube-state-metrics, blackbox;
                 dashboards/ holds the Grafana dashboard
ci/              Bash steps the Jenkinsfile runs (can also be run by hand)
scripts/         Server setup, first deployment, NGINX Ingress and Rancher installers
Jenkinsfile      The pipeline
```

## Services, URLs and logins

`<server-ip>` is the server's address. With your own domain, most apps also get
a name ([domain names](#optional-your-own-domain-names)); the NodePort
addresses keep working.

| Service | Address | With a domain | Login |
|---------|---------|---------------|-------|
| Odoo | `http://<server-ip>:30080` | `odoo.<domain>` | Created when the database is created |
| Metabase | `http://<server-ip>:30300` | `metabase.<domain>` | Created in Metabase's setup wizard |
| Grafana (monitoring) | `http://<server-ip>:30030` | `grafana.<domain>` | `admin` / password ① |
| Keycloak (single sign-on) | `http://<server-ip>:30180/admin` | `auth.<domain>/admin` | `admin` / password ② |
| WSO2 API Manager portals | `https://<server-ip>:30943/publisher`, `/devportal`, `/admin`, `/carbon` | `apim.<domain>` (HTTPS only) | `admin` / password ③ |
| WSO2 API Gateway | `https://<server-ip>:30243`, `http://<server-ip>:30280` | `gateway.<domain>` (HTTPS only) | API keys / tokens |
| Headlamp (Kubernetes web UI) | `http://<server-ip>:30446` | `headlamp.<domain>` | Token ⑤ |
| Jenkins | `http://<server-ip>:8080` | – | Created when unlocking Jenkins |
| Rancher (optional) | `https://<server-ip>:30443` | `rancher.<domain>` | `admin` / bootstrap password ④ |

Passwords are generated randomly by the scripts and stored in Kubernetes
Secrets. To read them on the server:

```bash
# ① Grafana
kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d; echo
# ② Keycloak
kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d; echo
# ③ WSO2
kubectl -n odoo18 get secret wso2-secret -o jsonpath='{.data.WSO2_ADMIN_PASSWORD}' | base64 -d; echo
# ④ Rancher (first login only)
kubectl -n cattle-system get secret bootstrap-secret -o go-template='{{.data.bootstrapPassword|base64decode}}{{"\n"}}'
# ⑤ Headlamp: full control (use headlamp-viewer-token for a read-only login)
kubectl -n headlamp get secret headlamp-admin-token -o jsonpath='{.data.token}' | base64 -d; echo
# Metabase's database user, for connecting Metabase to Odoo's data
kubectl -n odoo18 get secret metabase-secret -o jsonpath='{.data.MB_DB_PASS}' | base64 -d; echo
```

If `kubectl` says it cannot connect, run it with `sudo`, or set
`export KUBECONFIG=/etc/rancher/k3s/k3s.yaml` as root.

---

## Step 1: Prepare the server

**Size:** 2 vCPU, 8 GB RAM and 40 GB disk for Odoo, PostgreSQL, Metabase
(~1.5 GB RAM) and monitoring (~0.6 GB RAM, up to 8 GB disk). With Keycloak
(~1 GB RAM) and WSO2 API Manager (2–3 GB RAM) plan for **4 vCPU and 16 GB
RAM**, or skip WSO2 with `DEPLOY_WSO2=0` in Step 2. Rancher needs another 1–2 GB.

```bash
git clone https://github.com/kiran249/odoo18-custom-addons.git
```

```bash
cd odoo18-custom-addons && sudo ./scripts/setup-ubuntu-server.sh
```

The script installs and configures:

| Part | Details | Skip with |
|------|---------|-----------|
| Docker Engine | Used by Jenkins to build the image | `INSTALL_DOCKER=0` |
| k3s | Single-node Kubernetes, includes `kubectl`; installed without its default Traefik ingress. Its kubeconfig is copied to `/root/kubeconfig-odoo.yaml` for Jenkins | `INSTALL_K3S=0` |
| NGINX Ingress Controller | Serves the apps by domain name on ports 80/443 ([details](#optional-your-own-domain-names)) | `INSTALL_INGRESS=0` |
| Jenkins LTS + Java 21 | The `jenkins` user is added to the `docker` group | `INSTALL_JENKINS=0` |
| Data folders | `/var/lib/odoo18/{postgres,postgres-replica,filestore,prometheus,grafana}` | – |
| Firewall | If `ufw` is active: opens 80, 443, 8080, 30080, 30300, 30030, 30180, 30943, 30243, 30280 | – |

Use the `INSTALL_*=0` switches if, for example, you already have a cluster.
If the server is behind a cloud firewall or router, allow those ports there too.

## Step 2: Deploy everything to Kubernetes

Run once (safe to re-run later; it keeps existing passwords and data):

```bash
sudo POSTGRES_PASSWORD='choose-a-strong-password' ODOO_ADMIN_PASSWD='choose-a-master-password' ./scripts/deploy-k8s.sh
```

- `POSTGRES_PASSWORD` is the password of Odoo's database user `odoo`.
- `ODOO_ADMIN_PASSWD` is Odoo's **master password** (database manager).

It creates, in namespace `odoo18`: PostgreSQL primary and replica, Odoo,
Metabase, Keycloak and WSO2; in namespace `monitoring`: Prometheus, Grafana
and the exporters; and in namespace `headlamp`: the Headlamp web UI. All other
passwords are generated randomly. Skip a component
with `DEPLOY_REPLICA=0`, `DEPLOY_METABASE=0`, `DEPLOY_MONITORING=0`,
`DEPLOY_KEYCLOAK=0`, `DEPLOY_WSO2=0` or `DEPLOY_HEADLAMP=0` (all settings:
[reference](#deploy-k8ssh-settings-reference)). The first run takes a while:
the replica copies the primary, and Metabase, Keycloak and WSO2 initialise
their databases.

Odoo is then at `http://<server-ip>:30080`, still running the **stock
`odoo:18.0` image**: the custom modules arrive with the first pipeline run
(Step 4). Either create the database `ifmis-demo-test` there now, or let the first
`INSTALL` run create it. To use another database, pick it with the pipeline's
`DATABASE` parameter (or type it in `OTHER_DATABASE`).

## Step 3: Set up Jenkins

1. Open `http://<server-ip>:8080` and unlock it with the password from:

   ```bash
   sudo cat /var/lib/jenkins/secrets/initialAdminPassword
   ```

2. Install the plugins **Pipeline**, **Git**, **Credentials Binding** and
   **Timestamper**.
3. Add these credentials (**Manage Jenkins → Credentials**):

   | ID | Kind | Value |
   |----|------|-------|
   | `github-credentials` | Username with password | GitHub user + personal access token |
   | `dockerhub-credentials-new` | Username with password | Docker Hub user + access token |
   | `kubeconfig-odoo` | Secret file | Upload `/root/kubeconfig-odoo.yaml` (created by the setup script; `sudo cat` it and save it locally to upload) |

4. Create a **Pipeline** job → *Pipeline script from SCM* → Git → this
   repository, branch `main`, script path `Jenkinsfile`.
5. Click **Build Now** once. This first run fails at *Validate Modules*
   (no modules given); that is expected, it only makes Jenkins load the
   parameters. From then on the job shows **Build with Parameters**.

The image name (`DOCKER_IMAGE`), branch, namespace and database name are set in
the `environment` block at the top of the `Jenkinsfile`; change them there if
you use your own Docker Hub repository.

## Step 4: Install or upgrade modules (the pipeline)

**Build with Parameters**:

| Parameter | Value |
|-----------|-------|
| `DATABASE` | Database to work on: `ifmis-demo-test` (default) or `test-db`. Add more to the `choices` list in the `Jenkinsfile` |
| `OTHER_DATABASE` | Optional: any other database name; when filled in it is used instead of `DATABASE` |
| `MODULES` | Comma-separated module names, e.g. `just_todo,tbip_one2many_searchable` |
| `ACTION` | `INSTALL` (first time), `UPGRADE` (after changing a module's code), or `RESTORE` ([roll back](#roll-back-a-build-restore)) |
| `RESTORE_BUILD`, `RESTORE_IMAGE` | Only for `RESTORE` |

The usual workflow: change a module, bump its `version` in `__manifest__.py`,
push to `main`, run the pipeline with `ACTION` = `UPGRADE` and that module.

What an `INSTALL` / `UPGRADE` run does:

| # | Stage | What happens |
|---|-------|--------------|
| 1 | Checkout | Clones `main` |
| 2 | Validate Modules | Each module exists and has a valid `__manifest__.py` |
| 3 | Docker Access Check, Environment Check | Jenkins can use Docker; git, docker, kubectl and python3 exist |
| 4 | Build Docker Image | `rkiranreddy0296/odoo18-custom-addons:<build>` and `:latest`, and checks each module is inside |
| 5 | Push Docker Image | To Docker Hub |
| 6 | Backup | Saves the state **before** this run changes anything: database dump, filestore, the running image name and its addons (skipped parts: database/filestore that do not exist yet). Archived with the build |
| 7 | Install / Upgrade Modules | A Kubernetes Job runs `odoo -i` or `-u <modules> --stop-after-init` with the new image; its log is printed, and the build fails if it fails |
| 8 | Update and Verify Odoo Deployment | Odoo is switched to the new image and the rollout is awaited |

If step 7 fails, Odoo keeps running the previous image, but the database may be
partly changed: use [RESTORE](#roll-back-a-build-restore) on this build to undo it.

The `ci/` scripts can also be run by hand on the server with the same
environment variables the `Jenkinsfile` sets.

## Roll back a build (RESTORE)

Every pipeline run first saves the state **as it was before that run changed
anything** (archived with the build in Jenkins):

| File | Content |
|------|---------|
| `odoo-<build>-<ts>-database.txt` | Name of the database the backups are of |
| `odoo-<build>-<ts>-db.dump` | `pg_dump -Fc` of that database |
| `odoo-<build>-<ts>-filestore.tar.gz` | Filestore (attachments) of that database |
| `odoo-<build>-<ts>-image.txt` | Image the Odoo Deployment was running |
| `odoo-<build>-<ts>-addons.tar.gz` | Custom addons inside that image |

**To undo build N**, run the pipeline with **ACTION** = `RESTORE` and
**RESTORE_BUILD** = `N`, and **DATABASE** set to the database build N worked on
(MODULES is ignored). The restore stops without changing anything if the
selected database is not the one the backups were taken from. Example: build 12 upgraded a
module and broke something → restore build 12 to get back the database,
filestore and addons from just before build 12 ran.

The RESTORE run:

1. Copies build N's backups and checks them, and that the recorded image can
   still be pulled. If the image was deleted from Docker Hub, it rebuilds it
   from the addons archive as `...:restore-<this build>`.
2. Takes a fresh safety backup of the current state, so the restore itself can
   be undone by restoring this run's number.
3. Stops Odoo, drops and re-creates the selected database from the dump, replaces the
   filestore, then starts Odoo on the recorded image and waits for it.

Nothing changes if a check in step 1 fails. If something fails after the
database was dropped, Odoo is left stopped rather than running on
half-restored data: fix the cause and run the restore again.

Metabase keeps working after a restore (its read access is a role membership,
not per-table grants), and the replica follows automatically.

Builds made before image recording was added have no `image.txt`, and their
addons archive holds that build's *new* code. For those, also set
**RESTORE_IMAGE** to the image that ran before, usually
`rkiranreddy0296/odoo18-custom-addons:<N-1>`.

Without Jenkins, put one build's backup files in a folder and run on the server:

```bash
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml RESTORE_DIR=/path/to/folder DB_NAME=ifmis-demo-test DOCKER_IMAGE=rkiranreddy0296/odoo18-custom-addons ./ci/restore.sh
```

---

## Optional: your own domain names

To reach the apps as `http://odoo.example.com` instead of
`http://<server-ip>:30080`, the server runs the **NGINX Ingress Controller**
(the NGINX team's `nginx/kubernetes-ingress`, Helm chart
`oci://ghcr.io/nginx/charts/nginx-ingress`). It listens on ports 80 and 443 of
the server and sends each request to the right app by its host name, using the
rules in `k8s/ingress/`. (The community `kubernetes/ingress-nginx` controller
used in many tutorials was retired in March 2026 and is not used here.)

### 1. Install the controller

Already done by `setup-ubuntu-server.sh`. On an older server, run once:

```bash
sudo ./scripts/install-nginx-ingress.sh
```

It turns off k3s's built-in Traefik (it would hold ports 80 and 443), installs
Helm if missing, installs the controller into namespace `nginx-ingress` and
opens ports 80 and 443 in `ufw`. Check it:

```bash
kubectl -n nginx-ingress get svc
```

`EXTERNAL-IP` should show the server's address. Behind a cloud firewall or a
home router, also allow (or forward) TCP 80 and 443 to the server.

### 2. Add DNS records (DreamHost)

In the DreamHost panel open **Websites → Manage Websites**, choose your
domain, then **DNS settings** (or **Domains → DNS** in older panels), and
**Add Record** for each name: type **A**, value = the server's public IP
(`curl -4 ifconfig.me` on the server shows it).

| Name | Serves |
|------|--------|
| `odoo` | Odoo |
| `metabase` | Metabase |
| `grafana` | Grafana |
| `auth` | Keycloak |
| `apim` | WSO2 portals (`https://apim.<domain>` with HTTPS, otherwise `https://apim.<domain>:30943`) |
| `gateway` | WSO2 API Gateway (only with HTTPS) |
| `headlamp` | Headlamp (Kubernetes web UI) |
| `rancher` | Rancher (only if you install it) |

The domain must use DreamHost's name servers. New records usually work within
minutes (allow up to a few hours). Check:

```bash
dig +short odoo.example.com
```

### 3. Switch the apps to the names

Run the deploy script again with your domain (it keeps passwords and data):

```bash
sudo DOMAIN=example.com ./scripts/deploy-k8s.sh
```

This creates the Ingress rules, changes the public and single sign-on URLs of
Odoo, Keycloak, Grafana and WSO2 to the new names, restarts the pods whose
settings changed, and updates the Keycloak clients' redirect URLs.

Other names:

- One app: `ODOO_HOST`, `METABASE_HOST`, `GRAFANA_HOST`, `KEYCLOAK_HOST`,
  `HEADLAMP_HOST`, `WSO2_HOST`, `GATEWAY_HOST`, e.g. `ODOO_HOST=erp.example.com` (or
  `ODOO_HOST=example.com` for the bare domain; its DNS record name is then
  empty or `@`).
- An environment suffix on every name: `HOST_SUFFIX=-uat` gives
  `odoo-uat.example.com`, `metabase-uat.example.com`, and so on (DNS records
  `odoo-uat`, `metabase-uat`, …).

Afterwards:

- If `tbip_keycloak_sso` is installed, run the pipeline with **MODULES** =
  `tbip_keycloak_sso`, **ACTION** = `UPGRADE`, so Odoo's Keycloak button uses
  the new address.
- In **Metabase → Admin settings → General**, set **Site URL** to
  `http://metabase.example.com`. Odoo's **Settings → Metabase Dashboard (API)**
  can use that URL too, but then the Odoo server calls Metabase through the
  public IP; if your router does not loop such traffic back, keep
  `http://<server-ip>:30300` there.

Without a certificate the sites are plain HTTP and passwords travel
unencrypted: add HTTPS (next section) before using them over the internet.

## Optional: HTTPS with your own certificate

### What you need

- The **certificate**, its **private key** (PEM, without a passphrase) and the
  **intermediate** certificate(s). Certificates may be PEM or binary DER
  (`.cer` from Windows); the script converts them.
- The certificate must cover every name used: a wildcard `*.example.com`
  covers them all; otherwise each name (`odoo.`, `metabase.`, `grafana.`,
  `auth.`, `headlamp.`, and with WSO2 `apim.` and `gateway.`) must be in it.
  (Skip Headlamp with `DEPLOY_HEADLAMP=0` if your certificate lacks that name.)

The certificate authority's download (e.g. Sectigo: `yourdomain.cer`,
`OV intermediate.crt`, `OV CA Bundle.crt`, `Root R46.cer`) does **not**
contain the private key: it was created together with the CSR, wherever the
CSR was generated. Use the intermediate file as `TLS_CHAIN`; the root
certificate is not needed. If the certificate was bought through DreamHost,
its panel shows the certificate, private key and intermediate under the
domain's **SSL/TLS certificate** settings: paste each into its own file.

Converting other formats to PEM:

```bash
# .pfx / .p12 (certificate + key in one file); prompts for its password
openssl pkcs12 -in site.pfx -clcerts -nokeys -out certificate.crt
openssl pkcs12 -in site.pfx -nocerts -nodes -out private.key
openssl pkcs12 -in site.pfx -cacerts -nokeys -out ca_bundle.crt
# private key with a passphrase
openssl pkey -in encrypted.key -out private.key
```

### Turn it on

Copy the files to the server (e.g. `/root/certs/`, readable by root only), then:

```bash
sudo DOMAIN=example.com TLS_CERT=/root/certs/certificate.crt TLS_KEY=/root/certs/private.key TLS_CHAIN=/root/certs/ca_bundle.crt ./scripts/deploy-k8s.sh
```

Leave out `TLS_CHAIN` if `certificate.crt` already contains the whole chain
(several `-----BEGIN CERTIFICATE-----` blocks). The script checks that the key
belongs to the certificate, that it covers each name and has not expired, then:

- stores it in the Secret `site-tls` (namespaces `odoo18` and `monitoring`);
- adds it to every Ingress (`https://odoo.example.com`, …), with `http://`
  redirected to `https://`;
- moves WSO2 behind the ingress: portals at `https://apim.example.com/publisher`,
  `/devportal`, `/admin`, `/carbon`, gateway at `https://gateway.example.com`.
  From then on use these names, not port 30943. The plain-HTTP gateway stays on
  `http://apim.example.com:30280`;
- switches the public and single sign-on URLs to `https://`, restarts Odoo,
  Keycloak and Grafana, updates the Keycloak clients, and makes Keycloak trust
  the forwarded scheme and client address from nginx (only from the pod
  network `10.42.0.0/16`; set `POD_CIDR` if yours differs).

Afterwards, run the pipeline with **MODULES** = `tbip_keycloak_sso`,
**ACTION** = `UPGRADE`, and set Metabase's **Site URL** to `https://…`.

Check it from any computer:

```bash
curl -I https://odoo.example.com
```

```bash
openssl s_client -connect odoo.example.com:443 -servername odoo.example.com </dev/null | openssl x509 -noout -subject -issuer -enddate
```

### Renew or turn off

- Later runs of `deploy-k8s.sh` keep HTTPS as long as the Secret `site-tls` exists.
- **Renew:** run the same command with the new files; nginx picks up the new
  certificate without a restart. If Rancher uses it, also re-run
  `install-rancher.sh`.
- **Turn off:** `TLS=0` goes back to plain HTTP (and WSO2 back to its
  NodePorts and self-signed certificate).

---

## PostgreSQL primary and read replica

| Pod / Service | Role | Used by |
|---------------|------|---------|
| `postgres` | Primary, read/write | Odoo, the module Job, Metabase's own database, Keycloak, WSO2, backups and restore |
| `postgres-replica` | Hot standby, read-only, streams every change from the primary | Reports and ad-hoc queries (Metabase's data source) |

Check that replication works:

```bash
kubectl -n odoo18 exec deploy/postgres -- sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "SELECT application_name, state, sync_state, replay_lag FROM pg_stat_replication"'
```

Expect one row: `pg_replica1` with `state` = `streaming`.

Things to know:

- **No automatic failover.** If the primary is lost, Odoo is down until it is
  back. The replica holds an up-to-date copy that can be promoted by hand
  (`pg_ctl promote`).
- **Disk:** the replica is a second full copy of the database. While the
  replica is offline, the primary keeps WAL for it, up to 2 GB.
- **Re-seed the replica** if it was offline longer than that allowed (its log
  then says the slot or WAL is missing). Empty its data folder and start it
  again; it copies the primary afresh:

  ```bash
  kubectl -n odoo18 scale deployment/postgres-replica --replicas=0
  ```
  ```bash
  sudo find /var/lib/odoo18/postgres-replica -mindepth 1 -delete
  ```
  ```bash
  kubectl -n odoo18 scale deployment/postgres-replica --replicas=1
  ```
- Backups and RESTORE use the primary only; the replica follows.
- To run without the replica, use `DEPLOY_REPLICA=0` in Step 2.

<details>
<summary>How it is set up</summary>

- `k8s/postgres-config.yaml` holds `pg_hba.conf` for both servers: network
  logins and replication need a password (scram-sha-256). It is passed with
  `-c hba_file=...`, so it also applies to an existing data folder.
- The primary runs with `wal_level=replica`, `max_wal_senders=10`,
  `max_replication_slots=10`, `max_connections=300` and
  `max_slot_wal_keep_size=2GB`.
- On every start, the replica's first init container creates or updates the
  `replicator` role and the physical replication slot `replica1` on the
  primary. The password is in the Secret `postgres-replication-secret`
  (random). A slot named `odoo_replica` from an earlier version is copied to
  `replica1` (keeping its position, so no WAL is lost) and then dropped.
- On its first start, the second init container copies the primary with
  `pg_basebackup` into `/var/lib/odoo18/postgres-replica`. On every start it
  rewrites `primary_conninfo` (`application_name=pg_replica1`) and
  `primary_slot_name`, so a changed password is picked up.
- The replica runs with `hot_standby_feedback=on`, so long report queries are
  not cancelled by cleanup on the primary, and the same `max_connections` (a
  standby must allow at least as many connections as its primary).

</details>

## Metabase

Metabase (`k8s/metabase.yaml`) stores its own settings, questions and
dashboards in a separate database `metabase` (role `metabase`) on the primary.
Odoo only lists databases owned by its own user, so `metabase` does not appear
in Odoo's database selector. The `metabase` role is a member of
`pg_read_all_data`: it can read every Odoo table, including ones added later,
but cannot change them.

**Connect Metabase to Odoo's data:** open Metabase, finish the setup wizard,
then **Admin → Databases → Add database → PostgreSQL**:

| Field | Value |
|-------|-------|
| Host | `postgres-replica` (keeps report load off Odoo's database), or `postgres` without the replica |
| Port | `5432` |
| Database name | `ifmis-demo-test` |
| Username | `metabase` |
| Password | from `kubectl -n odoo18 get secret metabase-secret -o jsonpath='{.data.MB_DB_PASS}' \| base64 -d` |

Do not change `MB_ENCRYPTION_SECRET_KEY` in the Secret `metabase-secret`
later: Metabase uses it to encrypt saved connection passwords.

Back up Metabase's own content:

```bash
kubectl -n odoo18 exec deploy/postgres -- sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d metabase -Fc' > metabase.dump
```

## Metabase dashboards inside Odoo (`tbip_metabase_api`)

This module adds a **Metabase Dashboards** app to Odoo: Metabase dashboards
shown inside Odoo through signed (JWT) embedding, with per-dashboard group
access. The PyJWT library it needs is installed by `docker/Dockerfile`.

1. Install it with the pipeline: **MODULES** = `tbip_metabase_api`,
   **ACTION** = `INSTALL`.
2. In Metabase (**Admin settings**):
   - **Authentication → API keys**: create an API key.
   - **Embedding → Static embedding**: enable it and copy the embedding secret key.
3. In Odoo, **Settings → Metabase Dashboard (API)**:
   - **Metabase Site URL**: `http://<server-ip>:30300` (used both by the browser
     and by the Odoo server).
   - Paste the API key and the embedding secret key, then **Save**.
   - Click **Test Connection**, then **Sync Dashboards from Metabase**.
4. In Metabase, publish each dashboard for embedding: open it, **Share → Embed
   → Static embedding → Publish**. In Odoo, **Check Embedding Status** on the
   dashboard confirms it.

Users open **Metabase Dashboards → My Dashboards**. Limit a dashboard to some
users with **Allowed Groups** under **Configuration → Manage Dashboards**.

## Monitoring (Prometheus and Grafana)

Deployed into namespace `monitoring` (skip with `DEPLOY_MONITORING=0`).
Grafana: `http://<server-ip>:30030`, user `admin`, password ① from
[logins](#services-urls-and-logins).

The **Odoo stack overview** dashboard opens as the home page:

- **Services:** Odoo, Metabase and PostgreSQL up/down, replica streaming and lag.
- **PostgreSQL:** connections, database sizes and transactions.
- **Server:** CPU, memory, disk and network.
- **Pods:** CPU and memory per pod, plus restarts.

It is provisioned from `k8s/monitoring/dashboards/odoo-stack.json` (read-only
in Grafana): edit that file and re-run `deploy-k8s.sh`. You can also import
community dashboards (**Dashboards → New → Import**), e.g. ID `1860` (Node
Exporter Full) and `9628` (PostgreSQL), with the `Prometheus` data source.

| Component | What it measures |
|-----------|------------------|
| Prometheus | Stores all metrics (15 days, at most 8 GB, in `/var/lib/odoo18/prometheus`) and evaluates the alert rules |
| node-exporter | The server: CPU, memory, disk, network |
| cAdvisor (built into k3s) | CPU and memory of every container |
| kube-state-metrics | Pod status, restarts, deployments |
| postgres-exporter (primary and replica) | Connections, database sizes, transactions, replication state and lag; logs in as role `monitoring` (statistics only, no Odoo data) |
| blackbox-exporter | Whether Odoo (`/web/health`), Metabase and Grafana answer, and how fast |

**Alerts** (in `k8s/monitoring/prometheus-config.yaml`):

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

Firing alerts show in the dashboard's *Active alerts* panel and under
**Alerting → Alert rules**. **No notifications are sent yet**: add a contact
point (email, Slack, Telegram, …) in Grafana, or an Alertmanager. If you
skipped Metabase or the replica, their alerts (`MetabaseDown`, `PostgresDown`,
`ReplicaNotStreaming`, `ScrapeTargetDown`) fire permanently; remove those
targets and rules from `prometheus-config.yaml` if you do not want that.

Prometheus has no login, so it is only reachable inside the cluster. To open
its UI:

```bash
kubectl -n monitoring port-forward svc/prometheus 9090:9090
```

Then browse to `http://localhost:9090` → **Status → Targets**: every target
should be `UP`.

## Single sign-on (Keycloak)

Keycloak 26 (skip with `DEPLOY_KEYCLOAK=0`) uses its own database `keycloak`
on the primary. On its first start it imports the realm **odoo** with three
clients:

| Client | Used by | Notes |
|--------|---------|-------|
| `odoo` | Odoo (`tbip_keycloak_sso`) | Public client, redirect `<odoo-url>/auth_oauth/signin` |
| `grafana` | Grafana | Confidential; client roles `admin`, `editor`, `viewer` become Grafana roles |
| `wso2-apim` | WSO2 API Manager key manager | Confidential; its service account may manage clients |

**Admin console:** `http://<server-ip>:30180/admin`, user `admin`, password ②.
This bootstrap admin is meant to be temporary: create your own administrator
in the **master** realm, then delete `admin` (but see the note below).

**Users:** self-registration is off. Create users under **odoo → Users**,
give each an e-mail address and tick **Email verified**.

**Addresses:** the clients' redirect URLs are built from the public addresses.
Without a domain that is `PUBLIC_HOST` (default: the server's first IP), so
browsers must use that same address; set it if you reach the server by another
name or IP:

```bash
sudo PUBLIC_HOST=odoo.example.lan ./scripts/deploy-k8s.sh
```

When `PUBLIC_HOST` or `DOMAIN` changes, `deploy-k8s.sh` updates the clients
with `kcadm.sh`, logging in as the bootstrap `admin`. If that account is gone,
it prints a warning; then edit the URLs in the admin console (**Clients → … →
Settings**).

### Log in to Odoo with Keycloak

Install `tbip_keycloak_sso` with the pipeline (**ACTION** = `INSTALL`,
**MODULES** = `tbip_keycloak_sso`). Odoo's login page then shows **Log in with
Keycloak**.

- On the first Keycloak login, the account is linked to the Odoo user whose
  login or e-mail equals the Keycloak user's **verified** e-mail (exactly one
  match). After that the link is by Keycloak user id, so a later e-mail change
  does not matter.
- Without a matching Odoo user the login is refused, unless **Settings →
  Permissions → Customer Account: Free sign up** is on (then a portal user is
  created).
- Only tokens issued to the `odoo` client are accepted.
- The provider settings come from the `sso-config` ConfigMap and are refreshed
  on every module upgrade; they can also be edited under **Settings → Users &
  Companies → OAuth Providers** (developer mode).

### Log in to Grafana with Keycloak

Grafana shows **Sign in with Keycloak** and creates users on their first
login. Give users the `grafana` client role `admin` or `editor` in Keycloak
(**Users → … → Role mapping → Assign role → Filter by clients**); everyone
else is a Viewer. The local `admin` login keeps working.

## WSO2 API Manager

WSO2 API Manager 4.7.0, all-in-one (skip with `DEPLOY_WSO2=0`; needs 2–3 GB
RAM). Its data is in the databases `wso2am_db` and `wso2shared_db` on the
primary. The first start loads its schema and takes several minutes; watch it:

```bash
kubectl -n odoo18 logs -f deploy/wso2-apim
```

Below, `<wso2>` is `https://apim.<domain>` with
[HTTPS](#optional-https-with-your-own-certificate), otherwise
`https://<server-ip>:30943`.

| URL | What |
|-----|------|
| `<wso2>/publisher` | Create and publish APIs |
| `<wso2>/devportal` | Subscribe to APIs and get keys |
| `<wso2>/admin` | Key managers, throttling, settings |
| `<wso2>/carbon` | Users, roles, identity providers |
| `https://gateway.<domain>` (HTTPS), or `https://<server-ip>:30243` / `http://<server-ip>:30280` | API Gateway |

Without your own certificate WSO2 uses its self-signed one, so browsers warn
once. User `admin`, password ③. That password is only used when the admin
account is first created; change it later in the Carbon console, not in the
Secret.

### Keycloak as key manager

So that applications get their OAuth tokens from Keycloak:

1. Get the client secret of `wso2-apim`:
   ```bash
   kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.WSO2_CLIENT_SECRET}' | base64 -d; echo
   ```
2. In `<wso2>/admin`: **Key Managers → Add New Key Manager**, type
   **Keycloak**, name `Keycloak`.
3. **Well-known URL**:
   `http://keycloak.odoo18.svc.cluster.local:8080/realms/odoo/.well-known/openid-configuration`,
   then **Import**. Check that the issuer is Keycloak's public address, e.g.
   `https://auth.<domain>/realms/odoo` (or `http://<server-ip>:30180/realms/odoo`).
4. Under **Connector configurations**: client ID `wso2-apim` and the secret
   from step 1.
5. Save. In the Developer Portal, an application's **Production Keys** tab now
   offers Keycloak.

### Portal login through Keycloak (optional)

1. `<wso2>/carbon` → **Identity Providers → Add**, name `Keycloak`,
   **Federated Authenticators → OAuth2/OpenID Connect**: enable, client ID
   `wso2-apim`, the secret above, authorize URL
   `<keycloak>/realms/odoo/protocol/openid-connect/auth` (`<keycloak>` =
   `https://auth.<domain>` or `http://<server-ip>:30180`), token URL
   `http://keycloak.odoo18.svc.cluster.local:8080/realms/odoo/protocol/openid-connect/token`,
   callback URL `<wso2>/commonauth`.
2. Log in to the Publisher and the Developer Portal once, so their service
   providers exist. Then **Service Providers → apim_publisher** (and
   **apim_devportal**) → **Local & Outbound Authentication** → **Federated
   Authentication** → `Keycloak`.
3. Give the Keycloak users a matching role in WSO2 (e.g. via a role claim
   mapping in the identity provider), or they can log in but not publish.

## Headlamp (Kubernetes web UI)

[Headlamp](https://headlamp.dev/) is a web UI for the whole cluster, deployed
into namespace `headlamp` (skip with `DEPLOY_HEADLAMP=0`). It is much lighter
than Rancher (one small pod, about 64 MB of RAM). With it you can:

- see **nodes, pods, deployments, services**, ingresses, config maps, secrets,
  volumes, jobs and events in every namespace, with their status;
- read **pod logs** and open a **shell** inside a pod;
- **edit any object as YAML** (pencil icon), **delete** it (bin icon), scale or
  restart a deployment;
- **create** objects: the **+ Create** button takes any YAML, e.g. a new pod or
  deployment;
- see **CPU, memory and network charts** for nodes, pods and deployments,
  taken from Prometheus ([Monitoring](#monitoring-prometheus-and-grafana)).

Open `http://<server-ip>:30446` (or `https://headlamp.<domain>`, see
[domain names](#optional-your-own-domain-names)) and log in with a token. There
are two, both printed at the end of `deploy-k8s.sh`:

| Login | Can do | Token |
|-------|--------|-------|
| `headlamp-admin` | Everything (cluster-admin) | `kubectl -n headlamp get secret headlamp-admin-token -o jsonpath='{.data.token}' \| base64 -d` |
| `headlamp-viewer` | Look only: no changes, no Secrets | `kubectl -n headlamp get secret headlamp-viewer-token -o jsonpath='{.data.token}' \| base64 -d` |

Give the read-only token to people who only need to watch. The admin token
controls the whole server: keep it private. The login lasts 8 hours.

**Security.** Over plain `http://` the token crosses the network unencrypted,
so `setup-ubuntu-server.sh` does **not** open port 30446 in the firewall. Use
Headlamp through `https://headlamp.<domain>` ([HTTPS](#optional-https-with-your-own-certificate)),
or, on a trusted network only, open the port yourself:

```bash
sudo ufw allow 30446/tcp
```

**Replace a token** (e.g. after someone leaves): delete its Secret and run the
deploy script again, which creates a new one. The old token stops working at once.

```bash
kubectl -n headlamp delete secret headlamp-admin-token
```

```bash
sudo ./scripts/deploy-k8s.sh
```

**Charts.** Headlamp finds Prometheus by the label `headlamp-prometheus=true`
on the Service `monitoring/prometheus`. If the charts stay empty, open
**Settings → Cluster → Prometheus** in Headlamp and set the address to
`monitoring/prometheus:9090`. Detailed dashboards and alerts stay in Grafana.

## Rancher (Kubernetes GUI)

[Rancher](https://www.rancher.com/) gives the cluster a web console: browse
namespaces, pods, logs and events, open a shell in a pod or a `kubectl` shell
in the browser, edit Deployments, ConfigMaps and Secrets, and scale or restart
workloads. It is optional and installed separately, after the NGINX Ingress
Controller:

```bash
sudo ./scripts/install-rancher.sh
```

or, to also serve it as `https://rancher.<your-domain>`:

```bash
sudo DOMAIN=<your-domain> ./scripts/install-rancher.sh
```

- **Address:** `https://<server-ip>:30443` (change with `RANCHER_NODEPORT`;
  set `PUBLIC_HOST` if the server's first IP is not the one you browse to).
  With `DOMAIN` also `https://rancher.<domain>` (add a DNS A record `rancher`;
  `HOST_SUFFIX=-uat` gives `rancher-uat.<domain>`; `RANCHER_HOST` sets any
  name). Without `DOMAIN` the name is `https://rancher.<server-ip>.sslip.io`,
  which needs no DNS record. To move to your domain later, add the record and
  run the script again with `DOMAIN`.
- **Certificate:** if `deploy-k8s.sh` was run with `TLS_CERT` and the
  certificate covers the Rancher name (a wildcard does), it is reused; re-run
  `install-rancher.sh` after renewing it. Otherwise the script installs
  cert-manager and Rancher uses a self-signed certificate (the browser warns
  once). Force one with `RANCHER_TLS=site` or `RANCHER_TLS=self-signed`. The
  NodePort address always uses Rancher's own self-signed certificate.
- **First login:** user `admin`, bootstrap password ④. Rancher then asks for a
  new password and the server URL (the one the script printed). This cluster
  is listed as **local**.

Rancher runs in namespace `cattle-system` (plus its own `cattle-*` and
`fleet-*` namespaces). The script installs the latest stable charts and
re-running it upgrades Rancher in place. If Helm reports a `kubeVersion`
mismatch, pick a release from the Rancher support matrix that covers your k3s
version:

```bash
sudo DOMAIN=<your-domain> RANCHER_CHART_VERSION=<version> ./scripts/install-rancher.sh
```

**Security:** Rancher's admin can change everything in the cluster, including
reading every Secret. Use a strong password and add other users with limited
roles (**Users & Authentication**). Keycloak can be added as a login provider
there (**Auth Provider → Keycloak (OIDC)**, with a new client in the `odoo`
realm).

**Remove:** `helm uninstall` alone leaves custom resources and namespaces
behind:

```bash
helm uninstall rancher -n cattle-system
```

Then follow Rancher's "Removing Rancher" documentation (the `rancher-cleanup`
job) to delete the remaining `cattle-*` resources.

---

## Custom modules

| Module | Depends on | What it does |
|--------|-----------|--------------|
| `dummy_test_module` | `base` | A minimal model and menu, to test the pipeline end to end |
| `just_todo` | `base`, `mail` | To-do workflow on top of activities |
| `tbip_one2many_searchable` | `web` | Adds a search bar (filters, group by, favorites) to One2many fields |
| `tbip_metabase_api` | `base` | Metabase dashboards inside Odoo ([details](#metabase-dashboards-inside-odoo-tbip_metabase_api)) |
| `tbip_keycloak_sso` | `auth_oauth` | Log in to Odoo with Keycloak ([details](#log-in-to-odoo-with-keycloak)) |
| `sale_credit_control` | `sale`, `account` | Blocks confirming sales orders for customers over their credit limit, with overdue invoices or on credit hold; manager approval workflow (see its `README.md`) |
| `customer_health_score` | `sale`, `account` | Nightly 0–100 health score and segment (Champion, At Risk, Lost, …) per customer, score history, and alerts when a good customer slips away (see its `README.md`) |

To add a module: put its folder in `custom-addons/`, add any Python library it
needs to `docker/Dockerfile`, push, and run the pipeline with `ACTION` =
`INSTALL` and its name.

## deploy-k8s.sh settings reference

Pass these as environment variables, e.g. `sudo DOMAIN=example.com ./scripts/deploy-k8s.sh`.
The script can be re-run at any time: existing Secrets (passwords) are never
overwritten, because PostgreSQL and the other apps only read them on their
first start.

| Variable | Default | Meaning |
|----------|---------|---------|
| `POSTGRES_PASSWORD` | placeholder in `k8s/secret.yaml` | Odoo's database password (first run only) |
| `POSTGRES_USER` | `odoo` | Odoo's database user (first run only) |
| `ODOO_ADMIN_PASSWD` | value from the previous run, else placeholder | Odoo master password |
| `METABASE_DB_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD`, `WSO2_ADMIN_PASSWORD` | random | Initial passwords (first run only) |
| `DEPLOY_REPLICA`, `DEPLOY_METABASE`, `DEPLOY_MONITORING`, `DEPLOY_KEYCLOAK`, `DEPLOY_WSO2`, `DEPLOY_HEADLAMP` | `1` | `0` skips that component |
| `PUBLIC_HOST` | server's first IP | Address browsers use, for URLs without a domain |
| `DOMAIN` | – | Serve apps by name through the NGINX Ingress ([details](#optional-your-own-domain-names)) |
| `HOST_SUFFIX` | – | e.g. `-uat` → `odoo-uat.<domain>` |
| `ODOO_HOST`, `METABASE_HOST`, `GRAFANA_HOST`, `KEYCLOAK_HOST`, `HEADLAMP_HOST`, `WSO2_HOST`, `GATEWAY_HOST` | `odoo.<domain>`, … | Override one name |
| `TLS_CERT`, `TLS_KEY`, `TLS_CHAIN` | – | Certificate files for HTTPS ([details](#optional-https-with-your-own-certificate)) |
| `TLS` | auto | `0` turns HTTPS off |
| `TLS_SECRET` | `site-tls` | Name of the certificate Secret |
| `POD_CIDR` | `10.42.0.0/16` | Pod network Keycloak trusts for forwarded headers |

## Troubleshooting and notes

**Useful commands**

```bash
kubectl -n odoo18 get pods                 # status of everything
kubectl -n odoo18 logs -f deploy/odoo      # Odoo log (also: postgres, metabase, keycloak, wso2-apim)
kubectl -n odoo18 logs job/odoo-module-install   # last module install/upgrade
kubectl -n odoo18 rollout restart deployment/odoo
```

**Common problems**

- *Jenkins: "Jenkins cannot access Docker"* – the `jenkins` user was added to
  the `docker` group after Jenkins started: `sudo systemctl restart jenkins`.
- *Pipeline: "Module directory not found"* – the name in `MODULES` must match
  the folder in `custom-addons/` on the `main` branch (pushed).
- *Odoo or another app shows the wrong address after login* – the public
  address changed: re-run `deploy-k8s.sh` with the right `PUBLIC_HOST` or
  `DOMAIN`, then upgrade `tbip_keycloak_sso`.
- *A pod stays `Pending`* – usually not enough memory: check
  `kubectl -n odoo18 describe pod <name>`, and skip WSO2 or Rancher on a small
  server.

**Notes**

- Archived backups are kept for every build. Delete old builds in Jenkins (or
  add a build discarder) when disk space runs low, but keep the ones you may
  want to roll back to.
- `k8s/secret.yaml` and `k8s/odoo-config.yaml` contain placeholder passwords.
  Pass real ones to `scripts/deploy-k8s.sh` instead of editing and committing them.
- The volumes are `hostPath` folders under `/var/lib/odoo18`, which suits a
  single server. For more than one node, use a storage class (k3s ships
  `local-path`) or network storage.
- If the Docker Hub repository is private, the cluster needs an image pull
  secret (`kubectl -n odoo18 create secret docker-registry ...`) referenced
  from the Odoo Deployment and the module Job.
