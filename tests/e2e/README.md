# NovaCorp ERP: End-to-End Seed Data and Test Cases

Everything here is driven by [`erp_e2e.py`](erp_e2e.py). The script uses only the Python standard library. It talks to the system **only through the API gateway**, so every run exercises:

- JWT authentication
- gateway rate limiting
- service-to-service calls
- the Kafka event flow into finance and reporting

> **Local / test environments only.** The script refuses any target other than localhost unless `--allow-remote` is passed. Never point it at production.

---

## 1. How to run

Prerequisite: the stack is running (`podman-compose up -d`) and the gateway answers on `http://localhost:18080`.

```bash
python3 tests/e2e/erp_e2e.py seed     # create fixed qa-* personas + load accounts + catalogue + stock + orders
python3 tests/e2e/erp_e2e.py accounts # print fixed human-tester personas & local passwords for UI login
python3 tests/e2e/erp_e2e.py test     # run the 42 test cases (exit code 1 on any failure)
python3 tests/e2e/erp_e2e.py all      # seed, then test
```

| Option | Default | Purpose |
|---|---|---|
| `--accounts N` | `40` | Number of seed accounts (30–50 recommended) |
| `--base-url URL` | `http://localhost:18080` (or `$ERP_BASE_URL`) | Gateway to target |
| `--origin URL` | `http://localhost:18090` | Frontend origin used for the CORS tests |
| `--allow-remote` | off | Allow a non-localhost target (shared test environment only) |

**Reset everything** (wipes the database, Kafka and Redis volumes, then re-seeds):

```bash
podman-compose down -v && podman-compose up -d
rm -f tests/e2e/.seed-accounts.json
python3 tests/e2e/erp_e2e.py all
```

Delete `.seed-accounts.json` whenever you wipe the volumes. Otherwise the script tries to log in with passwords for accounts that no longer exist.

---

## 2. Seed data

All seed data lives in the built-in tenant **`default`** (`00000000-0000-0000-0000-000000000001`). The identity API can only register users into existing tenants, and this is the only tenant the migrations create.

| Data | Re-run behaviour |
|---|---|
| Accounts | Registered once, then only logged in on later runs |
| Items, vendors, customers | Matched by SKU / name, so never duplicated |
| Prices | Overwritten with the same values |
| Purchase orders and sales orders | **New ones are added on every run** (they represent activity) |

### 2.1 User accounts

#### A. Fixed Human-Tester Personas (Manual UI E2E Verification)

For manual browser verification by testers or judges, `erp_e2e.py seed` always creates **6 fixed role-named accounts** in tenant `default`:

| Username | Email | Tenant | Intended Manual Test Scope |
|---|---|---|---|
| `qa-admin` | `qa-admin@novacorp.test` | `default` | Full ERP walkthrough, login/logout & tenant verification |
| `qa-inventory` | `qa-inventory@novacorp.test` | `default` | Items, pricing, stock levels & warehouse receipts |
| `qa-sales` | `qa-sales@novacorp.test` | `default` | Customer sales orders & order confirmation |
| `qa-procurement` | `qa-procurement@novacorp.test` | `default` | Vendor purchase orders & goods receipt |
| `qa-finance` | `qa-finance@novacorp.test` | `default` | Accounts payable / receivable ledger verification |
| `qa-reporting` | `qa-reporting@novacorp.test` | `default` | Executive dashboards & CQRS reporting checks |

Print their local passwords anytime for copy-paste UI login (passwords stay strictly in the gitignored `tests/e2e/.seed-accounts.json` — never committed to Git):

```bash
# View fixed human-tester logins locally
python3 tests/e2e/erp_e2e.py accounts

# Optional: seed with a single local password of your choice (via env var, never committed)
ERP_TESTER_PASSWORD="<your-local-test-password>" python3 tests/e2e/erp_e2e.py seed
```

#### B. Automated Load / E2E Accounts (`seed-user-01` … `seed-user-40`)

| Field | Value |
|---|---|
| Usernames | `seed-user-01` … `seed-user-40` (count set by `--accounts`) |
| Emails | `seed-user-NN@novacorp.test` (the `.test` TLD can never receive real mail) |
| Tenant | `default` |
| Role | `ROLE_USER` (the identity service assigns this to every registered user) |
| Password | Random per environment: `Seed-` + 16 URL-safe random characters |
| Password storage | `tests/e2e/.seed-accounts.json`: gitignored, file mode `600`, never committed |

**Why the passwords are not listed here:** they are generated fresh in each environment so the repository never contains working credentials. That follows the challenge's "zero hardcoded secrets" rule, and gitleaks runs in CI.

To log in to the frontend as a seed user, look the password up locally:

```bash
python3 -c "import json;print(json.load(open('tests/e2e/.seed-accounts.json'))['seed-user-01'])"
```

The database migration also contains a pre-existing `admin` user (`admin@example.com`, `ROLE_ADMIN,ROLE_USER`). Only its BCrypt hash is in the repository and its password is unknown, so the tests do not use it.

> **Note:** no service enforces roles today. Every authenticated user can call every endpoint. Role-based authorisation is a recommended follow-up.

### 2.2 Items, prices and stock (25)

| SKU | Name | Unit price | Supplied by | Unit cost | Qty received |
|---|---|---|---|---|---|
| `SEED-SKU-001` | Seed part 001 | 12.50 | Seed Vendor 01 | 6.00 | 200 |
| `SEED-SKU-002` | Seed part 002 | 15.00 | Seed Vendor 02 | 6.00 | 200 |
| `SEED-SKU-003` | Seed part 003 | 17.50 | Seed Vendor 03 | 6.00 | 200 |
| `SEED-SKU-004` | Seed part 004 | 20.00 | Seed Vendor 04 | 6.00 | 200 |
| `SEED-SKU-005` | Seed part 005 | 22.50 | Seed Vendor 05 | 6.00 | 200 |
| `SEED-SKU-006` | Seed part 006 | 25.00 | Seed Vendor 06 | 6.00 | 200 |
| `SEED-SKU-007` | Seed part 007 | 27.50 | Seed Vendor 07 | 6.00 | 200 |
| `SEED-SKU-008` | Seed part 008 | 30.00 | Seed Vendor 08 | 6.00 | 200 |
| `SEED-SKU-009` | Seed part 009 | 32.50 | Seed Vendor 09 | 6.00 | 200 |
| `SEED-SKU-010` | Seed part 010 | 35.00 | Seed Vendor 10 | 6.00 | 200 |
| `SEED-SKU-011` | Seed part 011 | 37.50 | Seed Vendor 01 | 7.00 | 200 |
| `SEED-SKU-012` | Seed part 012 | 40.00 | Seed Vendor 02 | 7.00 | 200 |
| `SEED-SKU-013` | Seed part 013 | 42.50 | Seed Vendor 03 | 7.00 | 200 |
| `SEED-SKU-014` | Seed part 014 | 45.00 | Seed Vendor 04 | 7.00 | 200 |
| `SEED-SKU-015` | Seed part 015 | 47.50 | Seed Vendor 05 | 7.00 | 200 |
| `SEED-SKU-016` | Seed part 016 | 50.00 | Seed Vendor 06 | 7.00 | 200 |
| `SEED-SKU-017` | Seed part 017 | 52.50 | Seed Vendor 07 | 7.00 | 200 |
| `SEED-SKU-018` | Seed part 018 | 55.00 | Seed Vendor 08 | 7.00 | 200 |
| `SEED-SKU-019` | Seed part 019 | 57.50 | Seed Vendor 09 | 7.00 | 200 |
| `SEED-SKU-020` | Seed part 020 | 60.00 | Seed Vendor 10 | 7.00 | 200 |
| `SEED-SKU-021` | Seed part 021 | 62.50 | Seed Vendor 01 | 8.00 | 200 |
| `SEED-SKU-022` | Seed part 022 | 65.00 | Seed Vendor 02 | 8.00 | 200 |
| `SEED-SKU-023` | Seed part 023 | 67.50 | Seed Vendor 03 | 8.00 | 200 |
| `SEED-SKU-024` | Seed part 024 | 70.00 | Seed Vendor 04 | 8.00 | 200 |
| `SEED-SKU-025` | Seed part 025 | 72.50 | Seed Vendor 05 | 8.00 | 200 |

- Every item has the description `E2E seed item`.
- Unit price follows `10 + n × 2.5`.
- Stock arrives through purchase-order receipts (§2.4), not by direct stock edits. That way the inventory and finance events fire exactly as they would in production.

### 2.3 Vendors (10) and customers (20)

| Vendor | Email | Phone |
|---|---|---|
| Seed Vendor 01 … 10 | `vendorNN@supplier.test` | `+94-11-555-00NN` |

| Customer | Email | Phone |
|---|---|---|
| Seed Customer 01 … 20 | `buyerNN@customer.test` | `+94-77-555-00NN` |

`NN` matches the record number (for example, Seed Vendor 07 → `vendor07@supplier.test`, `+94-11-555-0007`). All contact details are fictitious: `.test` domains and `555` numbers.

### 2.4 Purchase orders (10 per seed run)

Each run creates one purchase order per vendor, submits it and receives it. That moves it through DRAFT → SUBMITTED → RECEIVED, which:

- adds 200 units to inventory per line
- publishes `procurement-events`
- makes the finance service post accounts payable

| Vendor | PO lines (SKUs, 200 units each) | PO total |
|---|---|---|
| Seed Vendor 01 | 001, 011, 021 | 4,200.00 |
| Seed Vendor 02 | 002, 012, 022 | 4,200.00 |
| Seed Vendor 03 | 003, 013, 023 | 4,200.00 |
| Seed Vendor 04 | 004, 014, 024 | 4,200.00 |
| Seed Vendor 05 | 005, 015, 025 | 4,200.00 |
| Seed Vendor 06 | 006, 016 | 2,600.00 |
| Seed Vendor 07 | 007, 017 | 2,600.00 |
| Seed Vendor 08 | 008, 018 | 2,600.00 |
| Seed Vendor 09 | 009, 019 | 2,600.00 |
| Seed Vendor 10 | 010, 020 | 2,600.00 |
| **Total per run** | **25 SKUs × 200 units** | **34,000.00** |

### 2.5 Sales orders (2 per account per seed run, 80 with 40 accounts)

Each account places two single-line orders for **2 units**. Eight run in parallel, so stock reservation is exercised under concurrency. A confirmed order:

- reserves stock in inventory, priced from master data
- publishes `sales-events`
- makes finance post revenue and receivables
- makes reporting update its monthly revenue read model

| Account | Order 1 (customer, SKU) | Order 2 (customer, SKU) |
|---|---|---|
| seed-user-01 | Seed Customer 01, SKU 001 | Seed Customer 02, SKU 002 |
| seed-user-02 | Seed Customer 03, SKU 004 | Seed Customer 04, SKU 005 |
| seed-user-03 | Seed Customer 05, SKU 007 | Seed Customer 06, SKU 008 |
| seed-user-04 | Seed Customer 07, SKU 010 | Seed Customer 08, SKU 011 |
| seed-user-05 | Seed Customer 09, SKU 013 | Seed Customer 10, SKU 014 |
| seed-user-06 | Seed Customer 11, SKU 016 | Seed Customer 12, SKU 017 |
| seed-user-07 | Seed Customer 13, SKU 019 | Seed Customer 14, SKU 020 |
| seed-user-08 | Seed Customer 15, SKU 022 | Seed Customer 16, SKU 023 |
| seed-user-09 | Seed Customer 17, SKU 025 | Seed Customer 18, SKU 001 |
| seed-user-10 | Seed Customer 19, SKU 003 | Seed Customer 20, SKU 004 |
| seed-user-11 | Seed Customer 01, SKU 006 | Seed Customer 02, SKU 007 |
| seed-user-12 | Seed Customer 03, SKU 009 | Seed Customer 04, SKU 010 |
| seed-user-13 | Seed Customer 05, SKU 012 | Seed Customer 06, SKU 013 |
| seed-user-14 | Seed Customer 07, SKU 015 | Seed Customer 08, SKU 016 |
| seed-user-15 | Seed Customer 09, SKU 018 | Seed Customer 10, SKU 019 |
| seed-user-16 | Seed Customer 11, SKU 021 | Seed Customer 12, SKU 022 |
| seed-user-17 | Seed Customer 13, SKU 024 | Seed Customer 14, SKU 025 |
| seed-user-18 | Seed Customer 15, SKU 002 | Seed Customer 16, SKU 003 |
| seed-user-19 | Seed Customer 17, SKU 005 | Seed Customer 18, SKU 006 |
| seed-user-20 | Seed Customer 19, SKU 008 | Seed Customer 20, SKU 009 |
| seed-user-21 | Seed Customer 01, SKU 011 | Seed Customer 02, SKU 012 |
| seed-user-22 | Seed Customer 03, SKU 014 | Seed Customer 04, SKU 015 |
| seed-user-23 | Seed Customer 05, SKU 017 | Seed Customer 06, SKU 018 |
| seed-user-24 | Seed Customer 07, SKU 020 | Seed Customer 08, SKU 021 |
| seed-user-25 | Seed Customer 09, SKU 023 | Seed Customer 10, SKU 024 |
| seed-user-26 | Seed Customer 11, SKU 001 | Seed Customer 12, SKU 002 |
| seed-user-27 | Seed Customer 13, SKU 004 | Seed Customer 14, SKU 005 |
| seed-user-28 | Seed Customer 15, SKU 007 | Seed Customer 16, SKU 008 |
| seed-user-29 | Seed Customer 17, SKU 010 | Seed Customer 18, SKU 011 |
| seed-user-30 | Seed Customer 19, SKU 013 | Seed Customer 20, SKU 014 |
| seed-user-31 | Seed Customer 01, SKU 016 | Seed Customer 02, SKU 017 |
| seed-user-32 | Seed Customer 03, SKU 019 | Seed Customer 04, SKU 020 |
| seed-user-33 | Seed Customer 05, SKU 022 | Seed Customer 06, SKU 023 |
| seed-user-34 | Seed Customer 07, SKU 025 | Seed Customer 08, SKU 001 |
| seed-user-35 | Seed Customer 09, SKU 003 | Seed Customer 10, SKU 004 |
| seed-user-36 | Seed Customer 11, SKU 006 | Seed Customer 12, SKU 007 |
| seed-user-37 | Seed Customer 13, SKU 009 | Seed Customer 14, SKU 010 |
| seed-user-38 | Seed Customer 15, SKU 012 | Seed Customer 16, SKU 013 |
| seed-user-39 | Seed Customer 17, SKU 015 | Seed Customer 18, SKU 016 |
| seed-user-40 | Seed Customer 19, SKU 018 | Seed Customer 20, SKU 019 |

### 2.6 Data the test run itself creates

Each `test` run uses a random 6-hex-character run id (`<run>`), so its data never collides with seed data or earlier runs.

| Record | Values |
|---|---|
| Item | SKU `E2E-<run>`, name `E2E widget <run>`, price 25.00 |
| Vendor / customer | `E2E Vendor <run>` / `E2E Customer <run>` |
| Purchase order | 50 × `E2E-<run>` at 10.00 = 500.00, submitted and received |
| Sales orders | 4 units of `E2E-<run>` (confirmed, 100.00); 999 units of the same item (rejected) |
| Contended item | SKU `E2E-HOT-<run>`, price 5.00; one PO of 25 units at 2.00; then 40 concurrent 1-unit orders, one per seed account |
| Failed logins | Username `rate-probe` (this account does not exist), used only to trip the login rate limit |

---

## 3. Test cases (42 core + platform suite in §3.7)

Run `python3 tests/e2e/erp_e2e.py test`. The script prints PASS/FAIL per case and exits non-zero on any failure.

### 3.1 Platform (11)

| ID | Test | Method | Expected |
|---|---|---|---|
| PLT-01 | Gateway health | `GET /actuator/health` | `{"status":"UP"}` |
| PLT-02 | Inventory items | `GET /api/v1/items` with JWT | 200 |
| PLT-03 | Stock summary | `GET /api/v1/stock/summary` | 200 |
| PLT-04 | Customers | `GET /api/v1/customers` | 200 |
| PLT-05 | Vendors | `GET /api/v1/vendors` | 200 |
| PLT-06 | Sales orders | `GET /api/v1/orders` | 200 |
| PLT-07 | Purchase orders | `GET /api/v1/purchase-orders` | 200 |
| PLT-08 | Finance summary | `GET /api/v1/finance/summary` | 200 |
| PLT-09 | Finance ledger | `GET /api/v1/finance/ledger` | 200 |
| PLT-10 | Revenue report | `GET /api/v1/reports/revenue-summary` | 200 |
| PLT-11 | Inventory event report | `GET /api/v1/reports/inventory-events` | 200 |

Together these prove the gateway routes to all 7 domain services and each can reach its own database.

### 3.2 Authentication and trust boundary (10)

| ID | Test | Method | Expected |
|---|---|---|---|
| SEC-01 | No token | `GET /items` without `Authorization` | 401 |
| SEC-02 | Malformed token | `Bearer not.a.jwt` | 401 |
| SEC-03 | Tampered signature | Valid JWT with the last 2 characters changed | 401 |
| SEC-04 | Wrong password | Login a seed user with the wrong password | 400/401 |
| SEC-05 | Unknown tenant | Login with `tenantSlug: no-such-tenant` | 400 |
| SEC-06 | Token refresh | `POST /auth/refresh` with the refresh token, then call `/items` with the new access token | 200 and 200 |
| SEC-07 | Header spoofing with a valid JWT | Send `X-Tenant-Id` (random UUID), `X-User-Id: attacker` and `X-Roles: ROLE_ADMIN` along with a valid JWT | 200, and the same item count as an honest call: the gateway overwrote the headers from the token |
| SEC-08 | Header spoofing without a JWT | `X-Tenant-Id` / `X-User-Id` only | 401 |
| SEC-09 | CORS, allowed origin | `OPTIONS /auth/login` from `http://localhost:18090` | 200 |
| SEC-10 | CORS, unknown origin | `OPTIONS /auth/login` from `https://evil.example` | 403 |

### 3.3 Rate limiting (6)

The gateway applies Redis token buckets:

- **Login and refresh:** 5 requests/s per client IP, burst 20.
- **Most API routes:** 100/s per user, burst 200.
- **`/orders`:** 50/s per user, burst 100.

| ID | Test | Method | Expected |
|---|---|---|---|
| RL-01 | Login brute-force throttling | 40 rapid failed logins from one IP | 429 appears (observed at request #21, right after the burst of 20) |
| RL-02 | No bypass by spoofing the key | 5 more failed logins, each with a different fake `X-User-Id` | All 429: the gateway strips the header on public routes, so the IP bucket still applies |
| RL-03 | Limits are visible to clients | `GET /orders` | `X-RateLimit-Remaining` and `X-RateLimit-Burst-Capacity` headers present |
| RL-04 | Per-user throttling | 400 concurrent `GET /orders` as one user | Some 429s |
| RL-05 | Fair isolation | During the RL-04 flood, a second user calls `GET /orders` | 200: one noisy user cannot starve others |
| RL-06 | Graceful throttling | All RL-04 responses | No 5xx or connection errors (only 200/429) |

### 3.4 Business flow across services (10)

The test follows one item end to end: procurement → inventory → sales → Kafka → finance and reporting.

| ID | Test | Method | Expected |
|---|---|---|---|
| FLOW-01 | Set price | `POST /prices` 25.00 for `E2E-<run>` | 200/201 |
| FLOW-02 | Goods receipt | PO of 50 units → submit → receive | Status `RECEIVED` |
| FLOW-03 | Stock updated by procurement | `GET /stock/{item}` | `quantityOnHand = 50` |
| FLOW-04 | Order confirmation | Order 4 units | 201, status `CONFIRMED` |
| FLOW-05 | Price lookup in master data | Same order | `totalAmount = 100.00` (4 × 25.00) |
| FLOW-06 | Stock guard | Order 999 units | 409 Conflict |
| FLOW-07 | Revenue posted via Kafka | Poll `/finance/summary` (up to 30 s) | Revenue rises by ≥ 100.00 |
| FLOW-08 | Payable posted via Kafka | Same poll | Accounts payable rises by ≥ 500.00 |
| FLOW-09 | Reporting read model | `GET /reports/revenue-summary` | At least one month with `confirmedOrders > 0` |
| FLOW-10 | Inventory events consumed | `GET /reports/inventory-events` | `totalElements > 0` |

### 3.5 Concurrency (3)

| ID | Test | Method | Expected |
|---|---|---|---|
| CON-01 | No overselling | 40 accounts each order 1 unit of an item with only 25 in stock, all at once | Confirmed orders ≤ 25 |
| CON-02 | No lost updates | Compare `quantityReserved` with confirmed orders | Exactly equal (optimistic locking holds) |
| CON-03 | Contention fails cleanly | All 40 responses | Only 201/409, no 5xx |

### 3.6 Load profile (2)

Every seed account sends 10 reads (400 requests total) across items, customers, orders, stock, finance and reports, 32 at a time. The script prints throughput and latency percentiles.

| ID | Test | Expected |
|---|---|---|
| LOAD-01 | Stability under concurrent load | Zero 5xx or connection errors |
| LOAD-02 | Normal traffic is not throttled | Zero 429s (10 requests per user is far below the per-user bucket) |

---

### 3.7 Platform suite: local Azure-parity stack

These tests target the stack in `docker-compose.yml` through the edge (`http://localhost:18090`). See [`infra/README.md`](../../infra/README.md). Checks that use `podman exec` are skipped when podman is not installed. Before timed work, the suite warms up every service with side-effect-free probes.

| ID | Test | Expected |
|---|---|---|
| EDGE-01 | `GET https://localhost:18443/healthz` | 200 over TLS |
| EDGE-02 | TLS version negotiated | TLS 1.2 or 1.3 |
| EDGE-03 | Client forced to TLS 1.1 | Handshake refused |
| EDGE-04 | SPA response headers | `Content-Security-Policy`, `X-Frame-Options: DENY`, `nosniff` |
| EDGE-05 | `Server` header | No version disclosed |
| EDGE-06–09 | SQL injection, XSS, path traversal, command injection in query strings | 403 from the OWASP CRS WAF |
| EDGE-10 | `/sso/admin` through the public edge | 403 (admin console is loopback-only) |
| LB-01 | 20 API calls | Served by both `gw-a` and `gw-b` (`X-Served-By`) |
| LB-02 | Stop `api-gateway-a`, send 20 calls | All 200, all served by `gw-b` |
| LB-03 | Restart `api-gateway-a` | Rejoins the pool within 90 s |
| SSO-01 | OIDC discovery via `/sso` | Issuer `http://localhost:18090/sso/realms/novacorp` |
| SSO-02/03 | `sso-admin` IdP token → `/auth/sso/exchange` | ERP JWT with `ROLE_ADMIN, ROLE_USER`; API call 200 |
| SSO-04/05 | `sso-user` → exchange | ERP JWT with `ROLE_USER` only; API call 200 |
| SSO-06 | `sso-noroles` (no app role) → exchange | 403 |
| SSO-07 | Tampered IdP token | 401 |
| SSO-08 | ERP-issued HS256 token presented as an IdP token | 401 |
| SSO-09 | SSO user tries local password login | 401 |
| SEC-11 | `admin` / `Passw0rd!` (password published in V1 migration) | Refused (account disabled by the V2 migration) |
| INV-01 | Upload matching invoice PDF for a received PO | 201, `MATCHED` |
| INV-02 | Extracted fields | Invoice number, PO reference, total 500.00 |
| INV-03 | Download the stored PDF | Byte-identical (Blob/Azurite round trip) |
| INV-04 | Over-billed invoice (550.00, 55 units) | `NEEDS_REVIEW` with total and quantity discrepancies |
| INV-05 | Invoice for a PO whose goods are not received | `NEEDS_REVIEW` ("not received") |
| INV-06 | Non-PDF content | 415 |
| INV-07 | List invoices for the PO | At least 2 |
| NET-01 | TCP connect from the host to 5432, 6379, 9092, 10000, 4317/4318, 8080, 18080–18087 | All refused (only the edge and loopback admin UIs are published) |
| NET-02/03 | `wget example.com` from `postgres` and `identity-service` | Fails (internal networks have no egress) |
| NET-04 | `nslookup postgres` from the edge | Not resolvable (edge is not on the data network) |
| DB-01 | Plaintext TCP connection to PostgreSQL | Rejected (`hostnossl … reject`) |
| DB-02 | `pg_stat_ssl` for all application sessions | 100% TLS |
| DB-03 | `identity_user` opens `finance_db` | Permission denied (per-service roles) |
| DB-04 | `pg_stat_replication` on the primary | `standby_1` streaming |
| DB-05 | `pg_is_in_recovery()` on the standby | `t` (read-only hot standby) |
| DB-06 | Primary WAL position replayed on the standby | Within 15 s |
| SECRET-01 | Every container's environment vs every file in `./secrets` | No secret value appears in any env var |
| SECRET-02 | `/run/secrets` in identity-service | `DB_PASSWORD`, `JWT_SECRET` mounted as files |
| SECRET-03 | `redis-cli ping` without a password | `NOAUTH` |
| SECRET-04 | Kafka client without SASL credentials | Cannot list topics |
| OBS-01 | Grafana `admin/admin` | 401 (password comes from a secret file) |
| OBS-02 | Tempo search per service | Traces from the gateway, sales, inventory, procurement and finance |
| OBS-03 | One sales trace | Spans from `api-gateway` → `sales-service` → `inventory-service` |

**Seeded identity-provider users** (Keycloak realm `novacorp`, passwords in `.seed-accounts.json` under the `sso:` keys):

| Username | App roles | ERP roles after exchange |
|---|---|---|
| `sso-admin` | `ERP.Admin`, `ERP.User` | `ROLE_ADMIN`, `ROLE_USER` |
| `sso-user` | `ERP.User` | `ROLE_USER` |
| `sso-noroles` | none | refused (403) |

## 4. Latest results

Run on **2026-11-29**: local Podman, 8 GB Mac, each JVM capped at 512 MiB and 1 CPU.

- **Result:** 42 passed, 0 failed.
- **Seed:** 40/40 accounts, 25 items, 10 vendors, 20 customers, 10/10 purchase orders received. Sales orders confirmed: 75/80 on the first (cold) run, 80/80 on a warm re-run.
- **Rate limits:** login throttled at request #21; 5 of 400 flood requests throttled; the second user was unaffected.
- **Load:** 400 reads in 6.2 s (64 requests/s); latency p50 165 ms, p95 2,834 ms, max 4,199 ms; 0 errors, 0 throttled.
- **Concurrency:** 18 of 40 contended orders confirmed, `quantityReserved` = 18, no overselling.

These numbers come from a laptop with C1-only JIT, so they are not production numbers. In Azure, each replica gets 0.5 vCPU / 1 GiB with the full JIT and autoscales.

## 5. Known issue found by these tests

**Valid orders are rejected under contention.** In CON-01, only 18 of 40 orders were confirmed even though 25 units were available. The other 7 got 409 `Could not reserve stock due to high contention, please retry`. The same thing caused the 5 failed orders on the first (cold) seed run.

- **Cause:** `InventoryService` makes only 3 immediate attempts (`MAX_RETRIES = 3`, no back-off) after losing an optimistic-lock race on the same stock row.
- **Impact:** stock is never oversold, but genuine orders bounce during spikes such as month-end close.
- **Suggested fix:** about 6 attempts with jittered back-off, or a pessimistic row lock (`SELECT … FOR UPDATE`) for reservations.
- **Once fixed:** CON-01 should confirm exactly 25 orders.
