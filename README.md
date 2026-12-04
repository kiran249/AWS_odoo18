# Odoo 18 custom addons: Ubuntu server deployment

Custom modules (`custom-addons/`) are built into an image on top of `odoo:18.0`,
pushed to Docker Hub, and installed or upgraded on a single-node Kubernetes
cluster (k3s) by a Jenkins pipeline running on the same Ubuntu server.

```
custom-addons/   Odoo modules (just_todo, tbip_one2many_searchable)
docker/          Dockerfile for the custom image
k8s/             Namespace, Secret, ConfigMap, volumes, PostgreSQL, Odoo, module Job template
ci/              Bash steps the Jenkinsfile runs (also runnable by hand)
scripts/         Ubuntu server setup and first-time Kubernetes deployment
Jenkinsfile      Linux pipeline
```

## 1. Prepare the server (Ubuntu 22.04 or 24.04)

Minimum: 2 vCPU, 4 GB RAM, 30 GB disk.

```bash
git clone https://github.com/kiran249/odoo18-custom-addons.git
```

```bash
cd odoo18-custom-addons && sudo ./scripts/setup-ubuntu-server.sh
```

This installs Docker Engine, k3s (which provides `kubectl`), Jenkins LTS with
Java 21, adds the `jenkins` user to the `docker` group, creates
`/var/lib/odoo18/{postgres,filestore}` and opens ports 8080 and 30080 if `ufw`
is active. Skip a part with `INSTALL_DOCKER=0`, `INSTALL_K3S=0` or
`INSTALL_JENKINS=0` (for example if you already have a cluster).

## 2. Create PostgreSQL and Odoo in Kubernetes (once)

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
6. **Backup Database**: `pg_dump -Fc` of `test-db` into `backups/` (archived with the build). Skipped if the database does not exist yet.
7. **Install / Upgrade Modules**: a Kubernetes Job (`k8s/odoo-module-job.yaml`) runs `odoo -i|-u <modules> --stop-after-init` with the new image and the Odoo filestore mounted; its logs are printed and the stage fails as soon as the Job fails.
8. **Update and Verify Odoo Deployment**: `kubectl set image` and wait for the rollout.

## Restore a backup

```bash
kubectl -n odoo18 exec -i deploy/postgres -- sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d test-db --clean --if-exists' < backups/odoo-<build>-<date>.dump
```

## Notes

- `k8s/secret.yaml` and `k8s/odoo-config.yaml` contain placeholder passwords.
  Pass real ones to `scripts/deploy-k8s.sh` instead of editing and committing them.
- The volumes are `hostPath` on the node, which suits a single server. For more
  than one node, use a storage class (k3s ships `local-path`) or network storage.
- If the Docker Hub repository is private, the cluster needs an image pull secret
  (`kubectl -n odoo18 create secret docker-registry ...`) referenced from the
  Odoo Deployment and the module Job.
