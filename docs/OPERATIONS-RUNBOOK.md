# BengoERP DevOps Operations Runbook

## Overview

This runbook provides comprehensive operational procedures for managing BengoERP deployments in the Kubernetes environment. It includes troubleshooting guides, maintenance procedures, and emergency response protocols.

## Table of Contents

1. [Deployment Procedures](#deployment-procedures)
2. [Monitoring and Alerting](#monitoring-and-alerting)
3. [Troubleshooting](#troubleshooting)
4. [Maintenance Procedures](#maintenance-procedures)
5. [Emergency Procedures](#emergency-procedures)
6. [Performance Tuning](#performance-tuning)
7. [Security Procedures](#security-procedures)

## Deployment Procedures

### Standard Deployment

#### Pre-deployment Checklist
- [ ] Verify all tests pass in CI/CD pipeline
- [ ] Confirm database migrations are ready
- [ ] Check available resources in cluster
- [ ] Verify monitoring stack is operational
- [ ] Confirm backup procedures are in place

#### Deployment Steps

1. **Trigger Deployment**
   ```bash
   # For API deployment
   cd bengobox-erp-api
   git push origin main  # Triggers GitHub Actions workflow

   # For UI deployment
   cd bengobox-erp-ui
   git push origin main  # Triggers GitHub Actions workflow
   ```

2. **Monitor Deployment Progress**
   ```bash
   # Check ArgoCD application status
   kubectl get application erp-api -n argocd -o yaml
   kubectl get application erp-ui -n argocd -o yaml

   # Monitor pod status
   kubectl get pods -n erp --watch

   # Check deployment metrics
   ./scripts/deployment-metrics.sh monitor erp-api
   ```

3. **Verify Deployment Success**
   ```bash
   # Health check
   ./scripts/deployment-metrics.sh health erp-api
   ./scripts/deployment-metrics.sh health erp-ui

   # Application smoke tests
   curl -f https://erpapi.masterspace.co.ke/api/v1/health
   curl -f https://erp.masterspace.co.ke/health
   ```

### Rollback Procedures

#### Automated Rollback
The system automatically triggers rollback if health checks fail:

```bash
# Manual rollback trigger (if needed)
./scripts/deployment-metrics.sh rollback erp-api
```

#### Manual Rollback Steps

1. **Identify Previous Working Version**
   ```bash
   kubectl get application erp-api -n argocd -o jsonpath='{.status.history[1].revision}'
   ```

2. **Trigger Rollback**
   ```bash
   kubectl patch application erp-api -n argocd -p '{"spec":{"source":{"targetRevision":"PREVIOUS_REVISION"}}}'
   ```

3. **Monitor Rollback Progress**
   ```bash
   kubectl get application erp-api -n argocd --watch
   kubectl get pods -n erp -l app=erp-api --watch
   ```

4. **Verify Rollback Success**
   ```bash
   ./scripts/deployment-metrics.sh health erp-api
   ```

## Monitoring and Alerting

### Key Metrics to Monitor

#### Application Metrics
- API response times (target: < 2s for 95th percentile)
- Error rates (target: < 5%)
- Active users (baseline monitoring)
- Database query performance

#### Infrastructure Metrics
- CPU/Memory utilization (target: < 80%)
- Pod readiness (target: 100%)
- HPA scaling events
- VPA recommendations

### Alert Response Procedures

#### High API Error Rate Alert

1. **Acknowledge Alert**
   ```bash
   # Check current error rates
   kubectl exec deployment/erp-api -n erp -- curl -s http://localhost:9090/metrics | grep bengoerp_api_requests_total
   ```

2. **Investigate Root Cause**
   ```bash
   # Check pod logs for errors
   kubectl logs -l app=erp-api -n erp --tail=100

   # Check application health
   kubectl exec deployment/erp-api -n erp -- curl -f http://localhost:4000/api/v1/health
   ```

3. **Mitigate Issue**
   - Scale up if resource constrained
   - Check database connectivity
   - Review recent deployments for breaking changes

4. **Resolve and Document**
   - Apply fixes
   - Update monitoring thresholds if needed
   - Document incident in runbook

#### Database Connection Issues

1. **Check Database Status**
   ```bash
   kubectl get pods -n erp -l app=postgresql
   kubectl logs deployment/postgresql -n erp
   ```

2. **Verify Connectivity**
   ```bash
   kubectl exec deployment/erp-api -n erp -- nc -zv postgresql 5432
   ```

3. **Restart Services if Needed**
   ```bash
   kubectl rollout restart deployment/erp-api -n erp
   ```

## Troubleshooting

### Common Issues and Solutions

#### Ingress 503 (Service Temporarily Unavailable)

**Likely causes**: Service has no endpoints (selector/label mismatch), backend pod not listening on expected port, or ingress routing to wrong service/port.

**On the VPS, run:**
```bash
# 1) Verify ingress routing
kubectl -n erp get ingress
kubectl -n erp describe ingress erp-ui || true

# 2) Check service and endpoints
kubectl -n erp get svc erp-ui -o wide
kubectl -n erp get endpoints erp-ui -o wide

# If endpoints are empty => label/selector mismatch or pods not Ready
kubectl -n erp describe svc erp-ui | sed -n '/Selector/,$p' | head -5
kubectl -n erp get pods --show-labels | grep erp-ui || kubectl -n erp get pods --show-labels

# 3) Verify pod is listening on the targetPort (default 3000)
kubectl -n erp logs deploy/erp-ui --tail=100 || true
kubectl -n erp exec deploy/erp-ui -- sh -lc 'wget -qO- http://127.0.0.1:3000/health || curl -sf http://127.0.0.1:3000/health || true'

# 4) Ingress controller logs – look for "no endpoints" or upstream errors
kubectl -n ingress-nginx logs deploy/ingress-nginx-controller --tail=200 | grep -E "endpoint|upstream|no.*endpoints|unavailable" -i || true

# 5) Confirm DNS resolves to VPS IP and TLS is valid
nslookup erp.masterspace.co.ke || dig +short erp.masterspace.co.ke
openssl s_client -servername erp.masterspace.co.ke -connect erp.masterspace.co.ke:443 -brief </dev/null | head -5
```

**If endpoints are empty:**
1) Compare Service selector vs Pod labels and fix mismatch (most common root cause).
2) Sync Helm release via ArgoCD (ensures Deployment/Service labels align):
```bash
argocd app sync erp-ui
```
3) Reconcile labels quickly (temporary):
```bash
SEL=$(kubectl -n erp get svc erp-ui -o jsonpath='{.spec.selector.app}')
kubectl -n erp label deploy erp-ui app="$SEL" --overwrite
```

**If pod not listening:**
1) Check container logs for startup errors.
2) Ensure container listens on port 3000 and chart targetPort matches.
3) Redeploy:
```bash
kubectl -n erp rollout restart deploy/erp-ui
```

**If ingress misroutes:**
1) Verify ingress backend service name and port (should be the Service name and port 80).
2) Ensure ingress class is nginx and cert-manager issuer is correct.

#### Pod Crashes

**Symptoms**: Pods are restarting frequently or not starting

**Diagnosis**:
```bash
# Check pod status and events
kubectl describe pod <pod-name> -n erp

# Check logs for error messages
kubectl logs <pod-name> -n erp --previous

# Check resource limits
kubectl top pod <pod-name> -n erp
```

**Common Solutions**:
- Adjust resource requests/limits in values.yaml
- Check for liveness/readiness probe issues
- Verify environment variables and secrets

#### HPA Not Scaling

**Symptoms**: HPA not responding to load changes

**Diagnosis**:
```bash
# Check HPA status
kubectl describe hpa erp-api -n erp

# Verify metrics server
kubectl get deployment metrics-server -n kube-system

# Check custom metrics availability
kubectl get --raw /apis/custom.metrics.k8s.io/v1beta1
```

**Common Solutions**:
- Ensure metrics server is running
- Check custom metrics are properly exposed
- Verify HPA configuration in values.yaml

#### VPA Not Updating Resources

**Symptoms**: VPA recommendations not being applied

**Diagnosis**:
```bash
# Check VPA status
kubectl describe vpa erp-api -n erp

# Check admission controller
kubectl get mutatingwebhookconfigurations | grep vpa
```

**Common Solutions**:
- Ensure VPA admission controller is installed
- Check resource limits don't conflict with requests
- Verify VPA is enabled in the namespace

#### ArgoCD Sync Issues

**Symptoms**: Applications not syncing or showing errors

**Diagnosis**:
```bash
# Check application status
kubectl get application -n argocd -o yaml

# Check sync status
kubectl describe application erp-api -n argocd

# Check git repository access
kubectl exec deployment/argocd-repo-server -n argocd -- git ls-remote https://github.com/Bengo-Hub/devops-k8s.git
```

**Common Solutions**:
- Check git credentials and repository access
- Verify values.yaml syntax
- Review ArgoCD application configuration

## Maintenance Procedures

### Database Maintenance

#### Backup Procedures

The CronJob `infra/postgresql-backup` dumps every database each night at 23:30 EAT (`docs/object-storage.md`).

1. **Run it now**, for example before a risky migration
   ```bash
   kubectl -n infra create job --from=cronjob/postgresql-backup postgresql-backup-manual
   ```

2. **Check the last run**
   ```bash
   kubectl -n infra get jobs | grep postgresql-backup
   kubectl -n infra logs -l job-name=<job> -c pg-backup --tail=40
   ```
   It must say how many databases are in the dump, "Backup completed and verified" and "Offsite backup pushed to R2". The restore steps are under Data Recovery.

#### Log Rotation

1. **Application Logs**
   ```bash
   # Check current log size
   kubectl exec deployment/erp-api -n erp -- du -sh /var/log/app/

   # Rotate logs if needed (application-specific)
   kubectl exec deployment/erp-api -n erp -- logrotate /etc/logrotate.d/app
   ```

2. **System Logs**
   ```bash
   # Check journal size
   kubectl exec deployment/erp-api -n erp -- journalctl --disk-usage

   # Rotate system logs
   kubectl exec deployment/erp-api -n erp -- journalctl --rotate
   ```

### Certificate Management

#### SSL Certificate Renewal

1. **Check Certificate Expiry**
   ```bash
   kubectl get certificates -n erp
   kubectl describe certificate erp-tls -n erp
   ```

2. **Manual Renewal (if needed)**
   ```bash
   # Trigger cert-manager renewal
   kubectl annotate certificate erp-tls -n erp cert-manager.io/issue-temporary-certificate=true
   ```

#### Certificate Troubleshooting

1. **Check cert-manager Status**
   ```bash
   kubectl get pods -n cert-manager
   kubectl logs -n cert-manager deployment/cert-manager
   ```

2. **Verify DNS and ACME Challenge**
   ```bash
   # Test DNS resolution
   nslookup erpapi.masterspace.co.ke

   # Check ACME challenge
   kubectl get challenges -n erp
   ```

#### Control-plane certificates (kubeadm)

kubeadm signs the API server, etcd, controller-manager, scheduler and admin certificates for one year. They expired on 2026-11-19 23:46 UTC: the apps kept serving, but kubectl and every CI deploy failed with `x509: certificate has expired`.

- **Automatic**: the `kubeadm-cert-renew.timer` node timer (installed by `scripts/cluster/set-node-maintenance-schedule.sh`) checks weekly and renews once any certificate has under 60 days left. It backs up `/etc/kubernetes` to `/root/k8s-pki-backup-<date>`, runs `kubeadm certs renew all`, restarts the static pods and waits for `/readyz`. Logs: `journalctl -u kubeadm-cert-renew`.
- **After a renewal**, refresh the `KUBE_CONFIG` repository secrets (base64 of the new `/etc/kubernetes/admin.conf`) on every repo that deploys to this cluster. The old admin cert in those secrets stays valid until its own date, so there are about 60 days to do it. Never commit the kubeconfig. The Mosuon repos (`mosuon-devops-k8s`, `game-stats-*`) use a different cluster.
- **Manual check**: `ssh mss-prod "kubeadm certs check-expiration"`. The CAs run to 2035.

### Resource Optimization

#### Right-sizing Resources

1. **Monitor Resource Usage**
   ```bash
   # Check current resource utilization
   kubectl top pods -n erp

   # Review VPA recommendations
   kubectl describe vpa erp-api -n erp
   ```

2. **Apply Resource Adjustments**
   ```bash
   # Update values.yaml with new resource limits
   yq eval '.resources.limits.cpu = "1000m"' -i apps/erp-api/values.yaml
   yq eval '.resources.limits.memory = "2Gi"' -i apps/erp-api/values.yaml

   # Commit and push changes
   git add apps/erp-api/values.yaml
   git commit -m "Optimize resource limits for erp-api"
   git push
   ```

#### HPA Tuning

1. **Analyze Scaling Patterns**
   ```bash
   # Review HPA metrics
   kubectl describe hpa erp-api -n erp

   # Check scaling events in Grafana
   # Navigate to HPA dashboard and analyze scaling patterns
   ```

2. **Optimize Scaling Parameters**
   ```bash
   # Adjust scaling thresholds based on analysis
   yq eval '.autoscaling.targetCPUUtilizationPercentage = 60' -i apps/erp-api/values.yaml
   yq eval '.autoscaling.minReplicas = 3' -i apps/erp-api/values.yaml
   ```

## Emergency Procedures

### Service Outage Response

#### Level 1: Partial Service Degradation

**Symptoms**: Some endpoints slow or failing, but service partially operational

**Response**:
1. **Immediate Actions**
   ```bash
   # Check service health
   curl -f https://erpapi.masterspace.co.ke/api/v1/health || echo "API health check failed"

   # Check pod status
   kubectl get pods -n erp -l app=erp-api

   # Check recent logs for errors
   kubectl logs -l app=erp-api -n erp --tail=50
   ```

2. **Investigation**
   - Check error rates and response times
   - Identify affected components
   - Review recent changes/deployments

3. **Mitigation**
   - Scale up if resource constrained
   - Restart failing pods
   - Check database connectivity

#### Level 2: Complete Service Outage

**Symptoms**: All services down, complete loss of functionality

**Response**:
1. **Immediate Actions**
   ```bash
   # Check cluster status
   kubectl cluster-info

   # Check node status
   kubectl get nodes

   # Check all application pods
   kubectl get pods -n erp --all-namespaces
   ```

2. **Emergency Contacts**
   - Notify on-call engineer
   - Alert development team
   - Inform stakeholders

3. **Recovery Steps**
   ```bash
   # Attempt automated recovery
   kubectl rollout restart deployment/erp-api -n erp
   kubectl rollout restart deployment/erp-ui -n erp

   # Check if automated rollback is needed
   ./scripts/deployment-metrics.sh rollback erp-api
   ./scripts/deployment-metrics.sh rollback erp-ui
   ```

4. **Post-Incident**
   - Document root cause
   - Implement preventive measures
   - Update runbook with lessons learned

#### Services crash-looping right after a node reboot

After a kured reboot every pod starts at once. Services now start in layers (infrastructure,
then auth-api, then the APIs that need it) through the chart's `wait-for-deps` init container,
and the shared auth client no longer exits when auth-api is late. Layers, the mechanism, how to
read the init container's log and how to add a dependency: `docs/STARTUP-ORDER.md`.

#### Everything down after a hard reset of the server

**Incident: 2026-12-29.** Every site answered 502 or 503 from 18:01:40 to 18:12 UTC. The server was
reset from outside the operating system. Its log stops in the middle of normal work: no shutdown
sequence, no kernel panic, no out-of-memory kill, 26% of memory in use, normal load. kured was not
involved (its window is 22:00 to 23:00 UTC). The same kind of stop happened on 2026-12-09 at 09:33
UTC, with the server back at 10:31. Only the hosting provider can say why.

PostgreSQL replayed its log and came back by itself. Redis did not: the end of its append-only file
was 2,002 zero bytes, so it refused to start (`Bad file format reading the append only file`).
auth-api waits for Redis and every API waits for auth-api, so nothing served until I repaired the
file.

**Tell a hard reset from a planned reboot:**
```bash
last -x reboot shutdown | head          # a planned one has a "shutdown" line before the "reboot"
journalctl -b -1 -n 30 --no-pager       # a hard reset ends without "Reached target Reboot"
```

**What to check, in this order:**
```bash
kubectl get pods -n infra               # postgresql, redis-master, pgbouncer
kubectl logs -n infra redis-master-0 -c redis --tail=20
kubectl get pods -n auth                # auth-api starts once Redis answers
kubectl get pods -n argocd              # a repo server that is down stops every deployment
```

**Redis** now repairs itself. `repair-aof.sh` (in `manifests/databases/redis-statefulset.yaml`) runs
before redis-server on the master and the replica. It cuts the damaged end off and keeps the old
files in `/data/aof-damaged`. It refuses when more than 1 MB would be lost and logs `not repaired, a
person must look at it`. In that case, copy the data directory first, then either accept the loss with
`redis-check-aof --fix appendonly.aof.manifest` or start from the replica's files.

**ArgoCD repo server** stuck on `ln: Already exists`: delete the pod. `install-argocd.sh` now patches
the step that caused it.

#### Node Cordoned / Stuck Drain (single-node cluster)

**Incident: 2026-08-18** — all `*.codevertexafrica.com` domains returned
Cloudflare 521 ("Host: Error") for 4+ hours, discovered via a client
screenshot rather than alerting. Root cause: `kured` (see
`apps/kured/app.yaml`) started its scheduled cordon → drain → reboot cycle,
but the drain could never complete — `redis-master`'s PDB (`minAvailable: 1`,
single replica) and `nats`'s PDB structurally cannot be satisfied by eviction
on this **single-node** cluster (there is nowhere else for the pod to go).
kured correctly refuses to force an eviction that would violate a PDB
(intentional — avoids data loss), so it just left the node cordoned and kept
retrying forever. A cordoned node accepts zero new pods, so every
Deployment-managed pod that got evicted during the drain (`pos-api`,
`pos-ui`, `ingress-nginx-controller`, `erp-api`, `library-api`, ...) sat
`Pending` indefinitely — including the ingress controller itself, which is
why *every* domain broke, not just one.

**Fast diagnosis:**
```bash
kubectl get nodes                        # STATUS shows "Ready,SchedulingDisabled"
kubectl get pods -A | grep Pending       # widespread Pending across namespaces = confirms it
kubectl logs -n kube-system -l name=kured --tail=50   # look for repeated
                                          # "Cannot evict pod as it would violate
                                          # the pod's disruption budget"
```

**Fast fix** (safe — does not touch the PDB or force any eviction):
```bash
kubectl uncordon <node-name>
```
Pods reschedule automatically within a couple of minutes. This does **not**
complete the pending reboot — the reboot-required sentinel is still set, so
kured will cordon again on its next `period` tick (hourly) and get stuck the
same way, indefinitely, until the underlying tension is resolved.

**Why not just loosen the PDBs?** Already considered and rejected —
force-evicting the only `redis-master` replica risks losing unpersisted
writes, and forcing `nats` risks message loss. Loosening them would let
kured "succeed," but only by removing the protection they exist for.

**Actual structural fix (not yet done):** add a second cluster node (see
`docs/ADD-WORKER-NODE.md`) so drains have somewhere to relocate PDB-protected
pods to, letting kured's cordon → drain → reboot → uncordon cycle complete as
designed instead of stalling. Until that lands, treat the pending OS reboot
as a **manual** maintenance task during the existing low-traffic window
(00:00–02:00 UTC / 03:00–05:00 EAT, see `apps/kured/app.yaml`): cordon,
manually stop/restart `redis-master` and `nats` yourself (accepting their
brief expected restart), reboot, uncordon.

**Detection gap closed:** `fleet-health-watcher`
(`manifests/monitoring-lite/fleet-health-watcher-deployment.yaml` — a
long-running Deployment since 2026-09-04, was a CronJob before that) previously
only checked pod container statuses and 3 blackbox URLs — a `Pending` pod
has no container status, so this whole class of failure was invisible to it
for 4+ hours. It now also checks `kubectl get nodes` for
`spec.unschedulable: true` directly and alerts by node name immediately.

### Data Recovery

#### Database Recovery

Every service database is in the one Postgres cluster in the `infra` namespace. The nightly backup is one file with all of them; `docs/object-storage.md` says where the copies are and how long they stay. Restore into a new database first, never over the live one.

1. **Check the server**
   ```bash
   kubectl -n infra exec postgresql-0 -c postgresql -- pg_isready
   kubectl -n infra get pods -l app=postgresql
   ```
   When only the primary is lost, promoting the replica is faster and loses less than a restore.

2. **Get the copy.** The newest one is on the backup volume, older ones are in R2 under `codevertex-platform-backups/postgresql/`. The file holds personal data of every tenant: keep it off shared machines and delete it when done.
   ```bash
   FILE=bengobox_YYYYMMDD_HHMMSS.sql.gz
   kubectl -n infra exec deploy/backup-server -c nginx -- cat /usr/share/nginx/html/$FILE > $FILE
   gzip -t $FILE && zcat $FILE | tail -n 3   # must end with "PostgreSQL database cluster dump complete"
   ```

3. **Restore one service's database under another name**
   ```bash
   DB=ordering
   PSQL="kubectl -n infra exec -i postgresql-0 -c postgresql -- psql -U admin_user"
   $PSQL -d postgres -c "CREATE DATABASE ${DB}_restore"
   zcat $FILE \
     | awk -v db=$DB '/^\\connect / { on = ($2 == db); next } on { print } /^\\unrestrict / { on = 0 }' \
     | $PSQL -d ${DB}_restore -q -v ON_ERROR_STOP=1
   ```
   The `awk` line cuts that one database out of the file. It must stop at `\unrestrict`: what follows creates the next database.

4. **Use it.** Compare it with the live database. For a few lost rows, copy only those rows back. To put the whole database back, stop the service, rename the live one to `<name>_broken`, rename `<name>_restore` to `<name>`, and start the service. Keep `_broken` until the outcome is checked.
   Stock, payments and orders live in different databases, so a full restore of one puts it behind the others by up to a day. Prefer copying rows.

5. **The whole server is lost.** Provision a new one (`docs/REPROVISIONING-GUIDE.md`), then load the full file into the empty cluster: `zcat $FILE | $PSQL -d postgres`. Everything written after the last nightly backup is gone.

#### File System Recovery

1. **Check Persistent Volumes**
   ```bash
   kubectl get pv
   kubectl get pvc -n erp
   ```

2. **Restore from Backup**
   ```bash
   # Restore application data
   kubectl cp /backup/app_data deployment/erp-api:/app/data -n erp
   ```

## Performance Tuning

### Database Optimization

#### Query Performance

1. **Monitor Slow Queries**
   ```bash
   # Enable query logging (temporary)
   kubectl exec deployment/postgresql -n erp -- psql -U postgres -c "ALTER SYSTEM SET log_min_duration_statement = 1000;"

   # Check slow query log
   kubectl exec deployment/postgresql -n erp -- tail -f /var/log/postgresql/postgresql.log | grep "duration: "
   ```

2. **Create Indexes**
   ```bash
   # Connect to database and create indexes based on slow query analysis
   kubectl exec deployment/postgresql -n erp -- psql -U postgres -d appdb -c "CREATE INDEX CONCURRENTLY idx_example ON table_name(column_name);"
   ```

#### Connection Pooling

1. **Monitor Connection Usage**
   ```bash
   kubectl exec deployment/postgresql -n erp -- psql -U postgres -c "SELECT count(*) FROM pg_stat_activity WHERE state = 'active';"
   ```

2. **Adjust Pool Settings**
   ```bash
   # Update connection pool configuration if needed
   kubectl patch configmap erp-api-config -n erp -p '{"data":{"DB_POOL_SIZE":"20"}}'
   ```

### Application Optimization

#### Memory Management

1. **Monitor Memory Usage**
   ```bash
   kubectl top pods -n erp
   kubectl describe nodes | grep -A 10 "Allocated resources"
   ```

2. **Optimize Memory Settings**
   ```bash
   # Adjust JVM or runtime memory settings if applicable
   yq eval '.resources.requests.memory = "256Mi"' -i apps/erp-api/values.yaml
   ```

#### Cache Optimization

1. **Monitor Cache Performance**
   ```bash
   # Check Redis performance
   kubectl exec deployment/redis -n erp -- redis-cli INFO | grep -E "(hit|miss)"
   ```

2. **Tune Cache Settings**
   ```bash
   # Adjust cache TTL and size limits based on monitoring data
   kubectl patch configmap erp-api-config -n erp -p '{"data":{"CACHE_TTL":"3600"}}'
   ```

## Security Procedures

## Automation & health-management (cronjobs / autoscale)

- Automated pod-cleanup CronJob runs periodic cleanup of Failed/Terminating pods and scales down repeatedly-failing Deployments. See `manifests/cleanup-cronjob.yaml` and `scripts/tools/cleanup-failed-pods.sh`.
- Pre-deploy health check script: `scripts/tools/pre-deploy-health-check.sh` — validates namespace capacity, pod limits, DB connectivity and required secrets before a release.
- Default replica/auto-scale strategy: conservative HPA/VPA settings for infra and app tiers (find defaults in `apps/*/values.yaml`). Sizing policy and the capacity report: `docs/scaling.md`.

### Nightly order

All nightly work finishes by 02:00 EAT (23:00 UTC), leaving hours to fix anything before the morning. The node runs on UTC and EAT is UTC+3. The order matters: backup before deletes, upgrades before the cleanup that removes their leftovers, and the reboot last.

| EAT | UTC | Job | Notes |
|---|---|---|---|
| Sun 23:00 | Sun 20:00 | `valhalla-data-refresh` | Weekly. Restarts valhalla only if the data changed |
| Sun 23:15 | Sun 20:15 | `planetiler-tile-refresh` | Weekly. Restarts the tileserver only if the data changed |
| 23:30 | 20:30 | `postgresql-backup` | Runs first so a fresh copy exists before anything is deleted |
| 23:45 | 20:45 | `platform-db-maintenance` | Retention deletes |
| 00:10 | 21:10 | `mx1-cert-renewal` | Acts only when the certificate changed |
| 00:15 | 21:15 | `apt-daily` (node) | Downloads package updates |
| 00:30 | 21:30 | `apt-daily-upgrade` (node) | Installs them, may request a reboot |
| Mon 00:20, Sun 00:40 | Sun 21:20, Sat 21:40 | `fstrim`, `e2scrub_all` (node) | Weekly disk maintenance |
| 00:50 | 21:50 | `cluster-daily-cleanup` | Removes what upgrades and deploys left behind |
| Sun 01:45 | Sat 22:45 | `kubeadm-cert-renew` (node) | Weekly. Renews the control-plane certificates once any has under 60 days left |
| Sun 03:00 to 04:00 | Sun 00:00 to 01:00 | kured reboot window | Weekly since 2026-11-20. Only if an upgrade requested a reboot |

The node timers are set by `scripts/cluster/set-node-maintenance-schedule.sh` (re-run it on a rebuilt node). Running through the day by design: `nats-consumer-replicas` (10 minutes), `auth-session-cleanup` (hourly), `ip-blacklist-check` and `nats-stream-retention` (6 hours), and the customer-facing `digitika-installment-reminder` at 11:00 EAT.

### What cleanup removes after upgrades and updates

| Leftover | Removed by |
|---|---|
| Unused container images, containerd and host Docker | `cluster-daily-cleanup` |
| Old kernels (the running one plus one fallback stay) and unused packages | `cluster-daily-cleanup`, unattended-upgrades |
| Config of removed packages, apt cache, old snap revisions | `cluster-daily-cleanup` |
| Failed, stuck, evicted and old completed pods, stale ReplicaSets, finished Jobs | `cluster-daily-cleanup` |
| Previous map data and build directories | The map refresh jobs, after verifying the new version |
| NATS durables with no subscriber | NATS server, after 7 days (InactiveThreshold) |
| Orphan PVCs | Reported by `cluster-daily-cleanup`, never deleted automatically: a volume can hold data with no other copy |

### Data retention (all automated, all discover their targets)

| What | Kept | Job |
|---|---|---|
| Audit log tables in every database (`audit_logs`, `*_audit_logs`, erp `payslip_audits`) | 30 days | `manifests/cleanup/platform-db-maintenance-cronjob.yaml`, nightly |
| Outbox events, published or failed | 7 days | same |
| Logistics `telemetry_points` | 90 days | same |
| MarketFlow `chat_sessions` | 90 days after last activity | same |
| auth `sessions` | until expired or revoked | same, plus the auth-session-cleanup CronJob |
| PostgreSQL full dump (`pg_dumpall`, includes Stalwart mail) | Newest 3 on R2 (`R2_KEEP`), latest 1 on the local volume. Each run replaces the oldest, so a manual run shortens the window by a day | `manifests/backup/postgresql-backup-cronjob.yaml`, nightly |
| NATS JetStream streams | 7 days and 512MiB each (DLQ 14 days) | `nats-stream-retention` in `manifests/nats-stream-retention-job.yaml` |
| NATS durables with no subscriber | deleted after 7 days | `nats-consumer-replicas`, same file |

Each job picks its targets from what exists (databases, tables, columns, streams), so a new service is covered without editing a list, and each job fails visibly if a step fails. Check a run with `kubectl -n infra logs job/<name> -c db-maintenance` or `kubectl -n messaging logs job/<name>`.

Quick remediation commands:

```bash
# Trigger the cleanup job manually
kubectl create job --from=cronjob/cleanup-failed-pods -n kube-system manual-cleanup-$(date +%s)

# Restart the pod-cleanup cronjob if missing
kubectl get cronjob -n kube-system cleanup-failed-pods
kubectl logs -n kube-system -l app=pod-cleanup --tail=100
```

---

## Common issues & prevention (extracted)

This section highlights recurring incidents and how to prevent them.

1) Helm template nil-pointer errors
- Ensure optional `.Values` sections exist in values.yaml (e.g. `migrations:`) or use safe template access.
- Validate templates with `helm template --debug --dry-run` before committing.

2) VPA eviction loop
- Only enable VPA when `metrics-server` is healthy. For unstable environments keep `verticalPodAutoscaling.enabled=false`.
- Emergency fix: `kubectl delete vpa -n <ns> <name>` and disable in values.yaml.

3) Pod limit exhaustion
- Monitor total pod count and avoid duplicate monitoring stacks on the same cluster.
- Reduce replica counts for low-priority workloads and apply conservative resource requests/limits.

4) Secret setup mismatches
- Source-of-truth for passwords is the in-cluster secret created by provisioning; CI must read DB passwords from the Kubernetes secret, not from repository environment variables.

5) Metrics-server unavailability
- Verify `kubectl top nodes` and `kubectl get deployment metrics-server -n kube-system` before enabling autoscalers.

Reference quick checks:

```bash
# Pod count by namespace
kubectl get pods --all-namespaces --no-headers | awk '{print $1}' | sort | uniq -c | sort -rn

# Check metrics server
kubectl get deployment metrics-server -n kube-system
kubectl get --raw "/apis/metrics.k8s.io/v1beta1/nodes"
```

---

### Security Best Practices

**Pipeline Security:**
- Trivy FS and Image scans run on each pipeline
- Use private image registries; set `REGISTRY_USERNAME`/`REGISTRY_PASSWORD`
- Store sensitive values only in Kubernetes Secrets; never commit plaintext
- Use GitHub Environments with protection rules for production
- Restrict Argo CD repo access to read-only deploy key
- Rotate `KUBE_CONFIG` tokens periodically

**Secret Management:**
- Store all secrets at organization level for consistency
- Use Kubernetes Secrets as source of truth for database passwords
- Never hardcode passwords in code or manifests
- Rotate secrets regularly (every 90 days recommended)
- Use strong, randomly generated passwords

**Access Control:**
- Use SSH key authentication only (disable password auth)
- Restrict Argo CD repository access to read-only deploy keys
- Use RBAC for Kubernetes cluster access
- Monitor access logs regularly
- Rotate SSH keys and tokens periodically

**Container Security:**
- Scan all container images with Trivy before deployment
- Use minimal base images
- Keep container images updated
- Run containers as non-root users when possible
- Use security contexts in Kubernetes manifests

### Security Procedures

### Access Management

#### SSH Key Rotation

1. **Generate New SSH Keys**
   ```bash
   ssh-keygen -t rsa -b 4096 -f ~/.ssh/id_rsa_deployment -N "codevertex"
   ```

2. **Update GitHub Secrets**
   ```bash
   # Update DOCKER_SSH_KEY in GitHub repository secrets
   gh secret set DOCKER_SSH_KEY < ~/.ssh/id_rsa_deployment.pub
   ```

3. **Rotate Kubernetes Access**
   ```bash
   # Update KUBE_CONFIG secret if needed
   kubectl get secret generic erp-deploy-token -n erp -o yaml > kubeconfig_backup.yaml
   # Generate new kubeconfig and update secret
   ```

#### Certificate Management

1. **Monitor Certificate Expiry**
   ```bash
   kubectl get certificates -n erp --sort-by=.metadata.creationTimestamp
   ```

2. **Automated Renewal**
   - cert-manager handles automatic renewal
   - Monitor for renewal failures
   - Set up alerts for certificates expiring within 30 days

### Security Monitoring

#### Vulnerability Scanning

1. **Container Image Scanning**
   ```bash
   # Scan images for vulnerabilities
   trivy image docker.io/codevertex/erp-api:latest
   trivy image docker.io/codevertex/erp-ui:latest
   ```

2. **Kubernetes Security**
   ```bash
   # Check for security issues
   kubectl get pods -n erp -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.securityContext}{"\n"}{end}'
   ```

#### Access Auditing

1. **Review Access Logs**
   ```bash
   # Check API access logs
   kubectl logs -l app=erp-api -n erp | grep -E "(401|403|404)"

   # Check Kubernetes audit logs
   kubectl logs -n kube-system audit-audit -f | head -20
   ```

## Contact Information

### Emergency Contacts
- **On-call Engineer**: +254-XXX-XXXXXX
- **DevOps Team Lead**: devops@bengoerp.com
- **Infrastructure Team**: infra@bengoerp.com

### Escalation Procedures
1. **Level 1**: On-call engineer notification
2. **Level 2**: DevOps team lead escalation
3. **Level 3**: Infrastructure team involvement
4. **Level 4**: External vendor support

## Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2024-01-XX | DevOps Team | Initial runbook creation |
| 1.1 | 2024-01-XX | DevOps Team | Added monitoring procedures |

---

*This runbook is maintained by the DevOps team. For updates or corrections, please contact devops@bengoerp.com.*
