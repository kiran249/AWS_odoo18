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
| Jenkins | `http://<server-ip>:8080` |

```
custom-addons/   Odoo modules (just_todo, tbip_one2many_searchable, dummy_test_module, tbip_metabase_api)
docker/          Dockerfile for the custom image
k8s/             Namespace, Secrets, ConfigMaps, volumes, PostgreSQL primary + replica, Odoo, Metabase, module Job
k8s/monitoring/  Prometheus, Grafana, node-exporter, kube-state-metrics, blackbox; dashboards/
ci/              Bash steps the Jenkinsfile runs (also runnable by hand)
scripts/         Ubuntu server setup and first-time Kubernetes deployment
Jenkinsfile      Linux pipeline
```

## 1. Prepare the server (Ubuntu 22.04 or 24.04)

Minimum: 2 vCPU, 8 GB RAM, 40 GB disk (Metabase needs about 1.5 GB RAM, monitoring about 0.6 GB RAM and up to 8 GB disk).

```bash
git clone https://github.com/kiran249/odoo18-custom-addons.git
```

```bash
cd odoo18-custom-addons && sudo ./scripts/setup-ubuntu-server.sh
```

This installs Docker Engine, k3s (which provides `kubectl`), Jenkins LTS with
Java 21, adds the `jenkins` user to the `docker` group, creates
`/var/lib/odoo18/{postgres,filestore}` and opens ports 8080, 30080 and 30300 if `ufw`
is active. Skip a part with `INSTALL_DOCKER=0`, `INSTALL_K3S=0` or
`INSTALL_JENKINS=0` (for example if you already have a cluster).

## 2. Create PostgreSQL (primary + replica), Odoo and Metabase in Kubernetes (once)

```bash
sudo POSTGRES_PASSWORD='choose-a-strong-password' ODOO_ADMIN_PASSWD='choose-a-master-password' ./scripts/deploy-k8s.sh
```

Odoo is then at `http://<server-ip>:30080`. Create the database named
`test-db` (or change `DB_NAME` in the Jenkinsfile), or let the first `INSTALL`
run create it.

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
