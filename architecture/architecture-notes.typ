// NovaCorp ERP - architecture notes sheet (3 pages). Build: typst compile architecture-notes.typ
#set page(paper: "a4", flipped: true, margin: 9mm)
#set text(font: "Helvetica Neue", size: 8.2pt, fill: luma(30))
#set par(justify: false, leading: 0.55em)
#set list(spacing: 0.55em)
#show heading.where(level: 2): it => block(below: 3pt, above: 7pt)[#text(size: 9.8pt, weight: "bold", fill: rgb("#1B4F72"))[#it.body]]

#let title(t, sub: none) = align(center)[
  #text(size: 13pt, weight: "bold", fill: rgb("#154360"))[#t]
  #if sub != none [ \ #text(size: 7.8pt, fill: luma(100))[#sub] ]
]
#let tbl(head-fill, cols, ..cells) = table(
  columns: cols, inset: 4.2pt, stroke: 0.4pt + luma(200),
  fill: (_, y) => if y == 0 { head-fill } else { white },
  ..cells,
)
#let c(hex, body) = text(fill: rgb(hex), weight: "bold")[#body]

// ══════════════════════════════════════════════════════════════════════
// PAGE 1: diagram, numbered request flow, legend
// ══════════════════════════════════════════════════════════════════════
#title("NovaCorp ERP: Microsoft Azure Target Production Architecture",
  sub: "CloudSpace v2.0 Grand Finale  •  2,000 employees, multi-site manufacturing  •  Southeast Asia, 3 Availability Zones  •  diagram source: architecture/generate_diagram.py")
#v(1mm)
#align(center)[#image("architecture-diagram.png", width: 100%, height: 72%, fit: "contain")]
#v(1mm)
#rect(fill: rgb("#F8F9F9"), stroke: 0.5pt + luma(200), radius: 3pt, inset: 5pt, width: 100%)[
  #text(size: 7.4pt)[
    *Request flow:* *1* Staff sign in with Microsoft Entra ID (SSO, MFA, Conditional Access); identity-service exchanges the Entra token for a 15-minute ERP JWT carrying tenant and roles. →
    *2* HTTPS to Azure Front Door Premium (TLS 1.2+, WAF managed OWASP rules, bot and login rate rules). →
    *3* Front Door reaches the internal Container Apps environment over *Private Link*, so the environment has no public IP. →
    *4a* `/*` goes to the frontend app; *4b* `/api/v1/*` goes to api-gateway on the same origin, so CORS is not needed. →
    *5* The gateway verifies the JWT, overwrites `X-Tenant-Id` / `X-User-Id` / `X-Roles`, and applies a per-user token bucket in Azure Managed Redis. →
    *6* Internal HTTP to domain services (ACA peer-to-peer encryption); sales calls inventory and master-data through Resilience4j circuit breakers. →
    *7* JDBC over TLS through a Private Endpoint to that service's own PostgreSQL database. →
    *8* Domain events go to Event Hubs over the Kafka protocol (SASL_SSL on 9093). →
    *9* finance and reporting consume them idempotently into the ledger and the read model. →
    *10* Invoice PDFs and reports go to private Blob storage; *11 (optional)* Document Intelligence extracts the invoice fields. →
    *12* Container Apps resolves Key Vault secret references with each service's user-assigned Managed Identity. →
    *13* OpenTelemetry data flows to Application Insights and Log Analytics, and alerts page on-call. *A/B* GitHub Actions (OIDC) builds, scans and pushes SHA-tagged images; Container Apps pulls them with `AcrPull` via Managed Identity. \
    *Legend:* #c("#1F618D")[Blue] public ingress (HTTPS / Private Link) | #c("#117A65")[Teal] internal service HTTP | #c("#C0392B")[Red] private data plane via Private Endpoint | #c("#7D3C98")[Purple] Kafka events | #c("#B9770E")[Amber dashed] identity / Managed Identity / Key Vault | #c("#566573")[Grey dotted] telemetry | #c("#1E8449")[Green] CI/CD supply chain. Red-shaded subnet: Private Endpoints only, public network access disabled on every PaaS resource.
  ]
]

// ══════════════════════════════════════════════════════════════════════
// PAGE 2: Top 5 decisions + threat model
// ══════════════════════════════════════════════════════════════════════
#pagebreak()
#title("Architecture Decisions and Security Posture")
#v(2mm)

#columns(2, gutter: 8mm)[
  == 1. Top 5 Architectural Decisions and Trade-offs
  #tbl(rgb("#EBF5FB"), (22%, 50%, 28%),
    [*Decision*], [*Why it fits NovaCorp*], [*Rejected alternative*],
    [*Azure Container Apps* (workload-profile env, Consumption profile, internal, zone-redundant)],
    [Runs the 8 Spring Boot images plus nginx with no cluster to operate. KEDA scales on HTTP concurrency, Kafka lag and a business-hours cron, so month-end peaks are paid per second and nights drop to the floor. Revisions give blue/green releases and instant rollback.],
    [*AKS*: always-on node pools sized for peak, plus cluster upgrades and patching that a small team cannot staff. *App Service*: no event-driven scaling and no scale-to-zero.],

    [*Front Door Premium + Private Link* to the ACA environment],
    [The only public endpoint. It includes the managed OWASP rule set, bot protection and login rate rules, and its Private Link origin means the compute tier has *no public IP at all*. It also provides a global edge for multi-site users.],
    [*Front Door Standard*: custom WAF rules only and no Private Link origin. *App Gateway WAF v2*: similar cost but a regional public IP to defend.],

    [*PostgreSQL Flexible Server*, one zone-redundant HA server, 7 logical databases],
    [Keeps database-per-service ownership (each service has its own database and least-privilege role, Flyway-managed) at one server's cost. A synchronous standby in AZ2 fails over automatically, and PITR keeps 35 days.],
    [*7 servers*: about 7× the cost. *Read replica*: not needed, because reporting-service is already an event-fed read model (CQRS).],

    [*Event Hubs Standard (Kafka endpoint)*],
    [The services already use Spring Kafka, so moving to Event Hubs is configuration-only (bootstrap server, SASL_SSL). It is zone-redundant, auto-inflates its throughput units for month-end, and has no brokers to patch.],
    [*Self-hosted Kafka*: brokers, controller quorum and patching on VMs. *Service Bus*: would require rewriting the producers and consumers.],

    [*Key Vault + Managed Identity* (one user-assigned identity per service)],
    [Container Apps secrets are *Key Vault references* resolved with each service's identity, scoped per secret (`Key Vault Secrets User`), so no image or workflow contains a credential. Rotation is a new revision. Target state: Entra passwordless auth to PostgreSQL, Redis and Event Hubs.],
    [Plain-text app settings or `.env`, CI secrets copied into containers, a shared service principal.],
  )

  #colbreak()

  == 2. Threat Model and Security Posture
  *Crown-jewel assets:* employee PII and credentials (`identity_db`), financial ledger (`finance_db`), JWT signing secret, supplier invoices (Blob), and tenant separation (the `tenant_id` on every row).
  #v(1mm)
  #tbl(rgb("#FDEDEC"), (26%, 26%, 48%),
    [*Threat*], [*Impact*], [*Control*],
    [Web exploits, credential stuffing, bots], [Account takeover, data exfiltration],
    [Front Door WAF (managed OWASP rules, bots, login rate rule); per-user and per-IP Redis token buckets in the gateway; Entra MFA and Conditional Access; BCrypt-hashed local credentials.],
    [Direct access to data services], [Database or storage dump],
    [Public network access *disabled* on PostgreSQL, Redis, Event Hubs, Storage, Key Vault and AI; Private Endpoints and Private DNS only; NSGs allow only `snet-aca` → `snet-pe`; Blob anonymous access off.],
    [Forged identity or tenant headers], [Cross-tenant data access],
    [The gateway is the trust boundary: it strips any client-supplied `X-Tenant-Id` / `X-User-Id` / `X-Roles` on *every* route and re-derives them from the verified JWT. Services sit behind internal-only ingress, so they are unreachable except through the gateway.],
    [Secret leakage via Git, images or CI], [Full platform compromise],
    [Key Vault references through Managed Identity, nothing baked into images; GitHub *OIDC federation* (no stored Azure password); `gitleaks` in CI; ACR admin user disabled; Key Vault purge protection.],
    [Eavesdropping, lateral movement], [Token or ledger interception],
    [TLS 1.2+ at the edge; ACA peer-to-peer encryption; `sslmode=require` to PostgreSQL; SASL_SSL to Event Hubs; AES-256 encryption at rest (platform keys; CMK optional for the finance database).],
    [Malicious or vulnerable image], [Code execution in production],
    [Immutable SHA-tagged images, Trivy scan gate in CI, `AcrPull`-only identity, Defender for Cloud recommendations, non-root JRE containers, no SSH or VMs.],
    [Insider or accidental deletion], [Data loss],
    [Azure RBAC least privilege via Entra groups, `CanNotDelete` resource locks, PITR, Blob soft delete and versioning, Activity Log to Log Analytics.],
  )
]

// ══════════════════════════════════════════════════════════════════════
// PAGE 3: HA/DR, scaling & FinOps, cost, AI
// ══════════════════════════════════════════════════════════════════════
#pagebreak()
#title("Resilience, Elastic Scaling, FinOps, Cost and Practical AI")
#v(2mm)

#columns(2, gutter: 8mm)[
  == 3. High Availability and Disaster Recovery
  #tbl(rgb("#EAF2F8"), (22%, 56%, 22%),
    [*Failure*], [*How the platform survives it*], [*RPO / RTO*],
    [Replica crash], [Liveness and readiness probes on `/actuator/health/*` restart the replica; the gateway and frontend keep at least 2 replicas in different zones; Resilience4j breakers stop cascading failures.], [0 / < 30 s],
    [Availability Zone outage], [The zone-redundant ACA environment reschedules replicas across AZ1–3; PostgreSQL fails over to the synchronous AZ2 standby; Redis HA, Event Hubs and ZRS storage are zone-redundant.], [0 / ≈ 2 min],
    [Accidental delete or corruption], [PostgreSQL point-in-time restore (35 days); Blob soft delete and versioning; Key Vault soft delete with purge protection; resource locks.], [≤ 5 min / < 1 h],
    [Region loss], [Geo-redundant PostgreSQL backups restore into the paired region (East Asia), and the platform is redeployed from IaC and CI. A warm standby region is deliberately not provisioned (cost).], [≤ 1 h / ≤ 8 h],
  )
  Event consumers are *idempotent* (a `processed_events` table keyed by event ID), so replays after failover never double-post to the ledger. Releases use ACA revisions with traffic splitting, and rollback is a single traffic switch.

  == 4. Elastic Scaling and FinOps for Month-End
  - *Compute follows demand:* the gateway and domain services scale on HTTP concurrency (about 50 requests per replica), from 1 to 10 replicas; finance and reporting scale on Event Hubs consumer lag. A KEDA cron rule raises the minimum to 2 during shift hours and month-end close, then drops back to 1 (procurement and reporting go to 0 overnight).
  - *Database and events:* PostgreSQL stays one General Purpose D2ds_v5 (vertical scale is a short restart at a planned window). Month-end reporting reads come from the reporting read model rather than the ledger. Event Hubs auto-inflates from 1 to 4 throughput units.
  - *Lean Java 21 runtime:* virtual threads replace the 200-thread Tomcat pool; SerialGC suits 0.5 vCPU / 1 GiB replicas; AppCDS layered images start fast. HikariCP is capped at 10 connections per replica, so even at maximum scale-out (5 × 10 + 2 × 6 replicas, ≈ 620 connections) the services stay under PostgreSQL's `max_connections`. *Roadmap:* GraalVM native images (Spring AOT) for about 60 MB RAM and sub-second cold starts, enabling scale-to-zero on more services.
  - *Guardrails:* Azure Cost Management budgets alert at 50 / 80 / 100%; alerts fire on p95 latency > 1 s, 5xx > 2%, consumer lag, and database CPU > 80%. Log Analytics uses a 30-day retention and the Basic plan for container console logs.

  #colbreak()

  == 5. Monthly Cost Estimate (pay-as-you-go list prices, USD)
  #table(
    columns: (40%, 42%, 18%), inset: 3.8pt, stroke: 0.4pt + luma(200),
    fill: (_, y) => if y == 0 { rgb("#EAFAF1") } else if y == 13 { rgb("#F2F3F4") } else { white },
    [*Service*], [*Tier / sizing*], [*≈ / month*],
    [Azure Front Door Premium], [Base fee + about 1 TB egress and requests], [\$350],
    [Azure Container Apps], [9 apps, Consumption, elastic floor-to-peak], [\$340],
    [PostgreSQL Flexible Server], [GP D2ds_v5, zone-redundant HA, 128 GB, geo backup], [\$310],
    [Azure Managed Redis], [Balanced B0 with HA], [\$60],
    [Private Endpoints + Private DNS], [6 endpoints, 6 zones], [\$50],
    [App Insights + Log Analytics], [About 15 GB/month, 30-day retention], [\$40],
    [NAT Gateway], [1 gateway + static public IP], [\$37],
    [Event Hubs], [Standard, 1 TU (auto-inflate to 4)], [\$25],
    [Container Registry], [Standard], [\$20],
    [AI Document Intelligence], [Prebuilt invoice, about 2k pages], [\$20],
    [Blob storage + Key Vault], [ZRS hot about 200 GB; Standard vault], [\$15],
    [*1-year PostgreSQL reservation + compute savings plan*], [*FinOps lever*], [*–\$150*],
    [*Estimated production total*], [*≈ \$0.56 per employee per month*], [*≈ \$1,120*],
  )
  #text(size: 7.6pt, fill: luma(80))[*Where the money is saved:* ACA bills per second, so sizing for peak all month (about 3× compute) would add roughly \$680; a reserved PostgreSQL instance instead of 7 servers; no Kafka or VM fleet; reporting reads served by the read model instead of a read replica. *Thin-slice deployment:* PostgreSQL Burstable B1ms without HA and a single-replica ACA environment, documented as a reduced-cost subset of this design.]

  == 6. Practical AI (Optional): Invoice Three-Way Match
  - *Bottleneck:* at month-end close, procurement and finance key in supplier PDF invoices by hand and match them against purchase orders and goods receipts. Both already exist in this platform (`purchase_orders`, `stock_receipts`).
  - *Solution:* an invoice uploaded to private Blob storage triggers a call to *Document Intelligence (prebuilt invoice model)* through its Private Endpoint with Managed Identity. The extracted supplier, PO number, lines and totals are matched against the PO and receipt, and only mismatches are queued for a human. No data leaves the tenant, and an approver signs off every ledger post.
  - *ROI:* about \$20/month against hours of manual keying per close, with fewer posting errors. It can be dropped without touching the core platform if it is not valued.
]
