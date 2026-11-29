# Local Platform: the Azure Architecture on One Laptop

`docker-compose.yml` runs a local copy of the target architecture in [`architecture/`](../architecture). Wherever a local equivalent exists, it uses the same mechanism as the Azure service. Only Azure-only capabilities, such as Availability Zones, KEDA autoscaling and Private DNS, are left to the Azure deployment.

## Start / stop

```bash
./scripts/local-secrets.sh          # once: generates ./secrets (gitignored)
podman-compose up -d --build        # ~3.8 GB RAM for everything
python3 tests/e2e/erp_e2e.py all    # seed + full test suite

podman-compose down                 # stop (keeps data)
podman-compose down -v              # stop and wipe all data volumes
```

| URL | What | Exposure |
|---|---|---|
| http://localhost:18090 | ERP app (SPA + `/api` + `/sso`) through the WAF | the only public entry point |
| https://localhost:18443 | Same, over TLS (self-signed certificate) | public |
| http://localhost:3000 | Grafana: traces, logs, metrics (user `admin`, password in `secrets/grafana_admin_password`) | loopback only |
| http://localhost:18180/sso/admin | Keycloak admin console (user `kcadmin`, password in `secrets/keycloak_admin_password`) | loopback only |

## Azure → local mapping

| Azure target (architecture diagram) | Local implementation | Same mechanism? |
|---|---|---|
| Front Door Premium + WAF (managed OWASP rules), TLS | `edge`: nginx + **OWASP Core Rule Set v4** (ModSecurity), TLS 1.2+, security headers | Same rule family. Front Door's managed DRS is derived from the OWASP CRS. |
| Private Link: compute has no public IP | Only `edge` publishes ports. Gateways, services and data have none. | Yes |
| VNet subnets + NSGs (`snet-aca`, `snet-pe`) | Networks `app` and `data` with `internal: true`: no route out, unreachable from the host | Equivalent isolation |
| Container Apps replicas + ingress load balancing | `api-gateway-a` / `-b` behind the edge's health-aware upstream pool | Yes (failover is tested) |
| Key Vault references + Managed Identity | `./secrets` files mounted at `/run/secrets`, read by Spring `configtree:` | Yes. Container Apps mounts Key Vault secrets as a secret volume the same way. |
| PostgreSQL Flexible Server, zone-redundant HA | `postgres` primary + `postgres-standby` (streaming replication over TLS) | Same engine (PostgreSQL 16), TLS-only access, per-service roles |
| Azure Managed Redis | `redis` with password authentication | Yes (Azure adds TLS on 10000: `REDIS_SSL=true`) |
| Event Hubs (Kafka endpoint) | `kafka` with SASL/PLAIN authentication | Same client settings. In Azure: `KAFKA_SECURITY_PROTOCOL=SASL_SSL` and an Event Hubs connection-string JAAS secret. |
| Blob Storage (private) | `azurite`, Microsoft's official Storage emulator | Same SDK. In Azure: `STORAGE_ACCOUNT_URL` plus Managed Identity instead of a connection string. |
| Entra ID (SSO, MFA, app roles) | `keycloak`: OIDC, PKCE, app roles `ERP.Admin` / `ERP.User` | Same OIDC flow. Change two settings (issuer + JWKS URL) to use Entra ID. |
| AI Document Intelligence (prebuilt-invoice) | Real REST client included; without an endpoint, a local PDF-text extractor runs | Set `DOCINT_ENDPOINT` to use the real service. It has no emulator. |
| Application Insights / Azure Monitor | OpenTelemetry Java agent → `otel-lgtm` (Grafana, Tempo, Loki, Prometheus) | Same agent / OTLP. In Azure: the Container Apps managed OpenTelemetry agent → App Insights. |

**Azure only (not reproducible locally):** Availability Zones, KEDA autoscaling, Private DNS zones, NAT Gateway, automatic PostgreSQL failover, point-in-time restore and geo-backups, Cost Management budgets, ACR and Managed Identity itself.

**Not PostgreSQL-compatible:** Azure SQL Database is SQL Server (T-SQL), so it cannot replace PostgreSQL without rewriting every schema and the data-access layer. The design uses Azure Database for PostgreSQL, so local and Azure run the same engine.

## Network layout

```
 host ──► edge (WAF, TLS) ──[app, internal]──► frontend
                                          ├──► api-gateway-a ┐  (load-balanced, shared Redis rate limits)
                                          ├──► api-gateway-b ┘
                                          └──► keycloak (/sso)
 gateways, services ──[data, internal]──► postgres ═TLS stream═► postgres-standby
                                       ├─► redis, kafka, azurite
                                       └─► otel-lgtm ──► Grafana (loopback :3000)
```

## Simulate failures

```bash
podman stop erp_api-gateway-a_1      # traffic continues on gw-b (edge retries + ejects the replica)
podman start erp_api-gateway-a_1

# Promote the standby (manual failover drill). Afterwards, recreate the stack.
podman exec -u postgres erp_postgres-standby_1 pg_ctl promote -D /var/lib/postgresql/data
```

## Secrets

`scripts/local-secrets.sh` generates random values into `./secrets` (mode 600, gitignored):

- **Database:** one password per service role, the admin password and the replication password.
- **Database TLS:** a self-signed key pair.
- **Application and platform:** the JWT signing key, the Redis password, the Kafka JAAS files, and the Keycloak and Grafana admin passwords.

No secret value is ever placed in an environment variable. The e2e suite checks this by comparing every container's environment against the secret files.
