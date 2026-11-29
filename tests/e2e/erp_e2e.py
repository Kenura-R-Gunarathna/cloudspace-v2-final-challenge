#!/usr/bin/env python3
"""NovaCorp ERP end-to-end seed + test suite (standard library only).

Everything goes through the public edge (WAF -> load-balanced API gateways), so a
run exercises the WAF, JWT auth, gateway rate limiting, service-to-service calls
(sales -> inventory/master-data, procurement -> inventory), the Kafka event flow
into finance + reporting, SSO via the identity provider and the invoice pipeline.
Infrastructure checks (network isolation, TLS-only database, replication, secret
hygiene, replica failover) use `podman exec` and are skipped when podman is absent.

    python3 tests/e2e/erp_e2e.py seed    # accounts + catalogue + stock + orders
    python3 tests/e2e/erp_e2e.py test    # security, rate-limit, flow, load tests
    python3 tests/e2e/erp_e2e.py all     # seed, then test

Options: --base-url (default http://localhost:18090, the edge), --accounts (default 40),
--origin (frontend origin for the CORS check, default http://localhost:18090).

Seed accounts get random passwords, stored in tests/e2e/.seed-accounts.json
(gitignored, mode 600) so re-runs log in instead of re-registering. Catalogue
data is idempotent by SKU / name; orders and purchase orders are added per run.
Refuses non-localhost targets unless --allow-remote is passed: never point this
at production.
"""

import argparse
import concurrent.futures as cf
import json
import os
import secrets
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CREDS_FILE = os.path.join(HERE, ".seed-accounts.json")
REPO = os.path.dirname(os.path.dirname(HERE))
SECRETS_DIR = os.path.join(REPO, "secrets")
PODMAN = shutil.which("podman")
KC_ADMIN = "http://localhost:18180/sso"          # Keycloak admin plane (loopback only)
GRAFANA = "http://localhost:3000"
EDGE_TLS = "https://localhost:18443"
SSO_USERS = [("sso-admin", ["ERP.Admin", "ERP.User"]), ("sso-user", ["ERP.User"]), ("sso-noroles", [])]
TENANT = "default"
N_ITEMS, N_VENDORS, N_CUSTOMERS = 25, 10, 20


# ---------------------------------------------------------------- HTTP -------
class Resp:
    def __init__(self, status, body, headers, ms):
        self.status, self.body, self.headers, self.ms = status, body, headers, ms

    def json(self):
        try:
            return json.loads(self.body) if self.body else None
        except ValueError:
            return None


def http_raw(method, url, data=None, headers=None, timeout=30, insecure_tls=False):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    ctx = ssl._create_unverified_context() if insecure_tls else None
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return Resp(r.status, r.read().decode(errors="replace"), dict(r.headers), (time.perf_counter() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.read().decode(errors="replace"), dict(e.headers), (time.perf_counter() - t0) * 1000)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return Resp(0, str(e), {}, (time.perf_counter() - t0) * 1000)


def form_post(url, fields, token=None):
    h = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return http_raw("POST", url, urllib.parse.urlencode(fields).encode(), h)


def http(method, url, body=None, token=None, headers=None, timeout=30):
    h = {"Accept": "application/json"}
    if body is not None:
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Resp(r.status, r.read().decode(), dict(r.headers), (time.perf_counter() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.read().decode(errors="replace"), dict(e.headers), (time.perf_counter() - t0) * 1000)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return Resp(0, str(e), {}, (time.perf_counter() - t0) * 1000)


class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def url(self, path):
        return f"{self.base}/api/v1{path}"

    def call(self, method, path, body=None, token=None, headers=None, retry_429=True):
        """Calls the gateway; on 429 waits for the token bucket to refill."""
        for attempt in range(12):
            r = http(method, self.url(path), body, token, headers)
            # Cold JVMs right after `up` can exceed the gateway timeout on their first
            # request: retry idempotent GETs only (never POSTs - no duplicate orders).
            if method == "GET" and r.status in (502, 503, 504) and attempt < 3:
                time.sleep(2)
                continue
            if r.status != 429 or not retry_429:
                return r
            time.sleep(1 + attempt * 0.5)
        return r

    def get_all(self, path, token):
        out, page = [], 0
        while True:
            sep = "&" if "?" in path else "?"
            r = self.call("GET", f"{path}{sep}size=200&page={page}", token=token)
            must(r.status == 200, f"GET {path} -> {r.status} {r.body[:200]}")
            data = r.json()
            out += data.get("content", [])
            if data.get("last", True):
                return out
            page += 1


def must(cond, msg):
    if not cond:
        raise RuntimeError(msg)


# ------------------------------------------------------------ accounts -------
def load_creds():
    if os.path.exists(CREDS_FILE):
        with open(CREDS_FILE) as f:
            return json.load(f)
    return {}


def save_creds(creds):
    fd = os.open(CREDS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(creds, f, indent=2)


TESTER_PERSONAS = [
    ("qa-admin", "Full ERP walkthrough & auth/tenant verification"),
    ("qa-inventory", "Items, stock levels & warehouse receipts"),
    ("qa-sales", "Customer sales orders & invoicing flow"),
    ("qa-procurement", "Vendor purchase orders & goods receipt"),
    ("qa-finance", "AP/AR financial ledger verification"),
    ("qa-reporting", "Dashboards & CQRS reporting verification"),
]


def ensure_account(api, creds, username, fixed_pw=None):
    """Register if new, then log in. Returns access token (or None)."""
    pw = creds.get(username)
    if pw is None:
        pw = fixed_pw or ("Seed-" + secrets.token_urlsafe(12))
        r = api.call("POST", "/auth/register", {
            "username": username, "email": f"{username}@novacorp.test",
            "password": pw, "tenantSlug": TENANT})
        if r.status not in (200, 201):
            print(f"  ! {username}: register -> {r.status} (exists without saved password? "
                  f"reset with `podman-compose down -v`)")
            return None
        creds[username] = pw
    r = api.call("POST", "/auth/login", {"username": username, "password": pw, "tenantSlug": TENANT})
    if r.status == 401:
        # Saved password but the account is gone (database volumes were reset):
        # register it again with the same password.
        reg = api.call("POST", "/auth/register", {
            "username": username, "email": f"{username}@novacorp.test", "password": pw, "tenantSlug": TENANT})
        if reg.status in (200, 201):
            r = api.call("POST", "/auth/login", {"username": username, "password": pw, "tenantSlug": TENANT})
    if r.status != 200:
        print(f"  ! {username}: login -> {r.status}")
        return None
    return r.json()["accessToken"]


def login_all(api, n, tester_pw=None):
    creds = load_creds()
    tokens = {}
    for user, _desc in TESTER_PERSONAS:
        tok = ensure_account(api, creds, user, fixed_pw=tester_pw)
        if tok:
            tokens[user] = tok
    for i in range(1, n + 1):
        user = f"seed-user-{i:02d}"
        tok = ensure_account(api, creds, user)
        if tok:
            tokens[user] = tok
    save_creds(creds)
    return tokens


def print_tester_accounts():
    creds = load_creds()
    if not creds:
        sys.exit(f"No seeded accounts found in {CREDS_FILE}. Run `python3 tests/e2e/erp_e2e.py seed` first.")
    print(f"Fixed Human-Tester Accounts (tenant: '{TENANT}')")
    print(f"{'USERNAME':<16} {'EMAIL':<30} {'PASSWORD':<24} PURPOSE")
    print("-" * 105)
    for user, desc in TESTER_PERSONAS:
        pw = creds.get(user, "<not seeded>")
        print(f"{user:<16} {user + '@novacorp.test':<30} {pw:<24} {desc}")


# ---------------------------------------------------------------- warm-up -----
def warm_up(api, token):
    """Touch every service's read and write path once so freshly started JVMs
    finish lazy initialisation before timed work (side-effect free: the write
    probes target a random id and end in 404)."""
    t0 = time.time()
    ghost = "00000000-0000-4000-8000-" + secrets.token_hex(6)
    probes = [("GET", p) for p in ("/items?size=1", "/stock/summary", "/customers?size=1", "/vendors?size=1",
                                   "/orders?size=1", "/purchase-orders?size=1", "/finance/summary",
                                   "/reports/revenue-summary", f"/prices/{ghost}")]
    probes += [("POST", f"/purchase-orders/{ghost}/submit"), ("POST", "/stock/reserve"),
               ("POST", "/orders"), ("POST", "/customers")]
    deadline = time.time() + 180
    for method, path in probes:
        while time.time() < deadline:
            r = api.call(method, path, {} if method == "POST" else None, token, retry_429=True)
            if r.status not in (0, 502, 503, 504):
                break
            time.sleep(3)
    print(f"  services warm ({time.time() - t0:.1f}s)")


# ----------------------------------------------------------------- seed ------
def find_or_create(api, token, path, key, wanted):
    """Idempotent create by a natural key (sku / name)."""
    existing = {row[key]: row for row in api.get_all(path, token)}
    result = []
    for body in wanted:
        row = existing.get(body[key])
        if row is None:
            r = api.call("POST", path, body, token)
            must(r.status in (200, 201), f"POST {path} {body[key]} -> {r.status} {r.body[:200]}")
            row = r.json()
        result.append(row)
    return result


def seed(api, n_accounts, tester_pw=None):
    t0 = time.time()
    print(f"== Seeding {api.base}  ({len(TESTER_PERSONAS)} human-tester personas + {n_accounts} load accounts, tenant '{TENANT}')")
    tokens = login_all(api, n_accounts, tester_pw=tester_pw)
    total_expected = len(TESTER_PERSONAS) + n_accounts
    print(f"  accounts ready: {len(tokens)}/{total_expected}  (passwords: {os.path.relpath(CREDS_FILE)})")
    must(tokens, "no account could log in")
    admin_tok = next(iter(tokens.values()))
    warm_up(api, admin_tok)

    items = find_or_create(api, admin_tok, "/items", "sku", [
        {"sku": f"SEED-SKU-{i:03d}", "name": f"Seed part {i:03d}",
         "description": "E2E seed item"} for i in range(1, N_ITEMS + 1)])
    vendors = find_or_create(api, admin_tok, "/vendors", "name", [
        {"name": f"Seed Vendor {i:02d}", "email": f"vendor{i:02d}@supplier.test",
         "phone": f"+94-11-555-{i:04d}"} for i in range(1, N_VENDORS + 1)])
    customers = find_or_create(api, admin_tok, "/customers", "name", [
        {"name": f"Seed Customer {i:02d}", "email": f"buyer{i:02d}@customer.test",
         "phone": f"+94-77-555-{i:04d}"} for i in range(1, N_CUSTOMERS + 1)])
    print(f"  catalogue: {len(items)} items, {len(vendors)} vendors, {len(customers)} customers")

    for i, item in enumerate(items, 1):
        r = api.call("POST", "/prices", {"itemId": item["id"], "unitPrice": 10 + i * 2.5}, admin_tok)
        must(r.status in (200, 201), f"set price -> {r.status} {r.body[:200]}")

    # Procurement: one PO per vendor covering a slice of items, submitted + received
    # -> inventory stock receipts -> procurement events -> finance accounts payable.
    received = 0
    for v_idx, vendor in enumerate(vendors):
        lines = [{"itemId": it["id"], "quantity": 200, "unitCost": 6 + k}
                 for k, it in enumerate(items[v_idx::N_VENDORS])]
        r = api.call("POST", "/purchase-orders", {"vendorId": vendor["id"], "lines": lines}, admin_tok)
        must(r.status in (200, 201), f"create PO -> {r.status} {r.body[:200]}")
        po = r.json()
        for step in ("submit", "receive"):
            r = api.call("POST", f"/purchase-orders/{po['id']}/{step}", None, admin_tok)
            must(r.status == 200, f"PO {step} -> {r.status} {r.body[:200]}")
        received += r.json()["status"] == "RECEIVED"
    print(f"  purchase orders received: {received}/{len(vendors)}")

    # Sales: every account places 2 orders -> stock reservation + sales events.
    users = list(tokens.items())
    jobs = [(tok, customers[(u * 2 + k) % len(customers)], items[(u * 3 + k) % len(items)])
            for u, (_, tok) in enumerate(users) for k in range(2)]

    def place(job):
        tok, cust, item = job
        return api.call("POST", "/orders", {"customerId": cust["id"],
                                            "lines": [{"itemId": item["id"], "quantity": 2}]}, tok)

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(place, jobs))
    ok = sum(1 for r in results if r.status in (200, 201) and r.json()["status"] == "CONFIRMED")
    print(f"  sales orders confirmed: {ok}/{len(jobs)}")
    for r in results:
        if not (r.status in (200, 201) and r.json()["status"] == "CONFIRMED"):
            print(f"    - {r.status}: {(r.json() or {}).get('message', r.body[:160])}")
    seed_sso_users()
    print(f"== Seed done in {time.time() - t0:.1f}s")
    return tokens


# ----------------------------------------------------------------- tests -----
class Suite:
    def __init__(self):
        self.passed, self.failed = 0, []

    def check(self, name, cond, detail=""):
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {name}" + (f"  ({detail})" if detail else ""))
        if cond:
            self.passed += 1
        else:
            self.failed.append(name)


def wait_bucket():
    time.sleep(5)  # let the per-IP login bucket (5/s, burst 20) refill


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))] if s else 0


def test(api, n_accounts, origin):
    s = Suite()
    print(f"== E2E tests against {api.base}")
    tokens = login_all(api, n_accounts)
    must(len(tokens) >= 2, "need at least 2 seeded accounts: run `seed` first")
    users = list(tokens.items())
    (_, tok_a), (_, tok_b) = users[0], users[1]
    warm_up(api, tok_a)

    print("-- platform")
    base_root = api.base
    s.check("edge /healthz is up", http_raw("GET", f"{base_root}/healthz").body == "OK")
    for path in ("/items", "/stock/summary", "/customers", "/vendors", "/orders", "/purchase-orders",
                 "/finance/summary", "/finance/ledger", "/reports/revenue-summary", "/reports/inventory-events"):
        r = api.call("GET", path, token=tok_a)
        s.check(f"GET {path} -> 200", r.status == 200, f"{r.status}, {r.ms:.0f} ms")

    print("-- authentication & trust boundary")
    s.check("no token -> 401", api.call("GET", "/items").status == 401)
    s.check("garbage token -> 401", api.call("GET", "/items", token="not.a.jwt").status == 401)
    s.check("tampered signature -> 401", api.call("GET", "/items", token=tok_a[:-2] + "xx").status == 401)
    r = api.call("POST", "/auth/login", {"username": users[0][0], "password": "wrong-password-1",
                                         "tenantSlug": TENANT})
    s.check("wrong password rejected", r.status in (400, 401), str(r.status))
    s.check("unknown tenant rejected", api.call("POST", "/auth/login", {
        "username": users[0][0], "password": "x" * 10, "tenantSlug": "no-such-tenant"}).status == 400)
    creds = load_creds()
    r = api.call("POST", "/auth/login", {"username": users[0][0], "password": creds[users[0][0]],
                                         "tenantSlug": TENANT})
    rr = api.call("POST", "/auth/refresh", {"refreshToken": r.json()["refreshToken"]})
    s.check("refresh token issues a working access token",
            rr.status == 200 and api.call("GET", "/items", token=rr.json()["accessToken"]).status == 200)
    honest = len(api.get_all("/items", tok_a))
    forged = api.call("GET", "/items?size=200", token=tok_a,
                      headers={"X-Tenant-Id": "99999999-9999-9999-9999-999999999999",
                               "X-User-Id": "attacker", "X-Roles": "ROLE_ADMIN"})
    s.check("forged X-Tenant-Id/X-User-Id/X-Roles are overwritten from the JWT",
            forged.status == 200 and forged.json()["totalElements"] == honest)
    s.check("forged identity headers without a JWT -> 401",
            api.call("GET", "/items", headers={"X-Tenant-Id": "x", "X-User-Id": "y"}).status == 401)
    pre = http("OPTIONS", api.url("/auth/login"), headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    s.check(f"CORS preflight from {origin} allowed", pre.status == 200)
    bad = http("OPTIONS", api.url("/auth/login"), headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    s.check("CORS preflight from unknown origin rejected", bad.status == 403, str(bad.status))

    print("-- rate limiting")
    wait_bucket()
    bad_login = {"username": "rate-probe", "password": "wrong-password-1", "tenantSlug": TENANT}
    codes = [api.call("POST", "/auth/login", bad_login, retry_429=False).status for _ in range(40)]
    s.check("login burst is throttled per IP (429 after burst)", 429 in codes,
            f"first 429 at request #{codes.index(429) + 1}" if 429 in codes else "no 429")
    spoof = [api.call("POST", "/auth/login", bad_login, headers={"X-User-Id": f"rotating-{i}"},
                      retry_429=False).status for i in range(5)]
    s.check("rotating a spoofed X-User-Id does not bypass the login limit", all(c == 429 for c in spoof),
            str(spoof))
    wait_bucket()

    r = api.call("GET", "/orders", token=tok_a)
    s.check("rate-limit headers exposed on API routes",
            "X-RateLimit-Remaining" in r.headers, r.headers.get("X-RateLimit-Burst-Capacity", "missing"))

    def flood(_):
        return api.call("GET", "/orders?size=1", token=tok_a, retry_429=False).status

    with cf.ThreadPoolExecutor(max_workers=48) as pool:
        futs = [pool.submit(flood, i) for i in range(400)]
        time.sleep(0.3)
        b_status = api.call("GET", "/orders?size=1", token=tok_b, retry_429=False).status
        flood_codes = [f.result() for f in futs]
    n429 = flood_codes.count(429)
    s.check("per-user bucket: flooding user gets 429 on /orders", n429 > 0, f"{n429}/400 throttled")
    s.check("per-user bucket: another user is unaffected during the flood", b_status == 200, str(b_status))
    s.check("flood produced no 5xx", not any(c >= 500 or c == 0 for c in flood_codes))
    time.sleep(3)

    print("-- business flow (procurement -> inventory -> sales -> events -> finance/reporting)")
    run = secrets.token_hex(3)
    item = api.call("POST", "/items", {"sku": f"E2E-{run}", "name": f"E2E widget {run}"}, tok_a).json()
    vendor = api.call("POST", "/vendors", {"name": f"E2E Vendor {run}"}, tok_a).json()
    cust = api.call("POST", "/customers", {"name": f"E2E Customer {run}"}, tok_a).json()
    s.check("set price", api.call("POST", "/prices", {"itemId": item["id"], "unitPrice": 25}, tok_a).status in (200, 201))
    fin0 = api.call("GET", "/finance/summary", token=tok_a).json()
    po = api.call("POST", "/purchase-orders", {"vendorId": vendor["id"], "lines": [
        {"itemId": item["id"], "quantity": 50, "unitCost": 10}]}, tok_a).json()
    api.call("POST", f"/purchase-orders/{po['id']}/submit", None, tok_a)
    rec = api.call("POST", f"/purchase-orders/{po['id']}/receive", None, tok_a).json()
    s.check("PO received", rec["status"] == "RECEIVED", rec["status"])
    stock = api.call("GET", f"/stock/{item['id']}", token=tok_a).json()
    s.check("stock on hand = 50 after receipt", float(stock["quantityOnHand"]) == 50, str(stock["quantityOnHand"]))

    r = api.call("POST", "/orders", {"customerId": cust["id"], "lines": [{"itemId": item["id"], "quantity": 4}]}, tok_a)
    order = r.json() or {}
    s.check("sales order CONFIRMED", order.get("status") == "CONFIRMED", f"{r.status} {order.get('status')}")
    s.check("order total uses master-data price (4 x 25 = 100)", float(order.get("totalAmount", 0)) == 100.0,
            str(order.get("totalAmount")))
    r = api.call("POST", "/orders", {"customerId": cust["id"], "lines": [{"itemId": item["id"], "quantity": 999}]}, tok_a)
    s.check("order beyond available stock rejected (409)", r.status == 409, str(r.status))

    deadline, fin1 = time.time() + 30, fin0
    while time.time() < deadline:
        fin1 = api.call("GET", "/finance/summary", token=tok_a).json()
        if float(fin1["revenue"]) >= float(fin0["revenue"]) + 100 and \
           float(fin1["accountsPayable"]) >= float(fin0["accountsPayable"]) + 500:
            break
        time.sleep(1)
    s.check("finance ledger posted revenue +100 via Kafka", float(fin1["revenue"]) >= float(fin0["revenue"]) + 100)
    s.check("finance ledger posted payable +500 via Kafka",
            float(fin1["accountsPayable"]) >= float(fin0["accountsPayable"]) + 500)
    rev = api.call("GET", "/reports/revenue-summary", token=tok_a).json() or []
    s.check("reporting read model has confirmed orders", any(m["confirmedOrders"] > 0 for m in rev))
    ev = api.call("GET", "/reports/inventory-events?size=5", token=tok_a).json() or {}
    s.check("reporting received inventory events", ev.get("totalElements", 0) > 0)

    test_invoices(s, api, tok_a, po["id"], item["sku"], vendor)

    print("-- concurrency (no overselling under contention)")
    hot = api.call("POST", "/items", {"sku": f"E2E-HOT-{run}", "name": "Contended item"}, tok_a).json()
    api.call("POST", "/prices", {"itemId": hot["id"], "unitPrice": 5}, tok_a)
    po = api.call("POST", "/purchase-orders", {"vendorId": vendor["id"], "lines": [
        {"itemId": hot["id"], "quantity": 25, "unitCost": 2}]}, tok_a).json()
    api.call("POST", f"/purchase-orders/{po['id']}/submit", None, tok_a)
    api.call("POST", f"/purchase-orders/{po['id']}/receive", None, tok_a)
    buyers = [tok for _, tok in users][:40]

    def buy(tok):
        return api.call("POST", "/orders", {"customerId": cust["id"],
                                            "lines": [{"itemId": hot["id"], "quantity": 1}]}, tok)

    with cf.ThreadPoolExecutor(max_workers=len(buyers)) as pool:
        res = list(pool.map(buy, buyers))
    confirmed = sum(1 for r in res if r.status in (200, 201) and r.json()["status"] == "CONFIRMED")
    final = api.call("GET", f"/stock/{hot['id']}", token=tok_a).json()
    s.check(f"{len(buyers)} concurrent buyers for 25 units: confirmed <= 25", confirmed <= 25, f"confirmed={confirmed}")
    s.check("reserved stock equals confirmed orders (no lost updates)",
            float(final["quantityReserved"]) == confirmed, f"reserved={final['quantityReserved']}")
    s.check("no 5xx under contention", not any(r.status >= 500 or r.status == 0 for r in res),
            str(sorted({r.status for r in res})))

    print("-- load profile (all seeded accounts reading concurrently)")
    paths = ["/items?size=20", "/customers?size=20", "/orders?size=20", "/stock/summary",
             "/finance/summary", "/reports/revenue-summary"]
    jobs = [(tok, paths[i % len(paths)]) for i, (_, tok) in enumerate(users) for _ in range(10)]
    t0 = time.perf_counter()
    with cf.ThreadPoolExecutor(max_workers=32) as pool:
        res = list(pool.map(lambda j: api.call("GET", j[1], token=j[0], retry_429=False), jobs))
    wall = time.perf_counter() - t0
    lat = [r.ms for r in res]
    errors = [r.status for r in res if r.status >= 500 or r.status == 0]
    print(f"     {len(res)} requests in {wall:.1f}s = {len(res) / wall:.0f} req/s | "
          f"p50 {pct(lat, 50):.0f} ms  p95 {pct(lat, 95):.0f} ms  max {max(lat):.0f} ms | "
          f"429: {sum(r.status == 429 for r in res)}  5xx: {len(errors)}")
    s.check("load: zero 5xx / connection errors", not errors)
    s.check("load: no throttling of normal per-user traffic", not any(r.status == 429 for r in res))

    test_edge(s, api)
    test_load_balancing(s, api, tok_a)
    test_sso(s, api)
    test_infrastructure(s)
    test_observability(s)

    print(f"== {s.passed} passed, {len(s.failed)} failed")
    for name in s.failed:
        print(f"   FAILED: {name}")
    return 1 if s.failed else 0


# ------------------------------------------------- infrastructure helpers -----
def read_secret(name):
    with open(os.path.join(SECRETS_DIR, name)) as f:
        return f.read().strip()


def pexec(container, cmd, timeout=60):
    """Run a shell command inside a compose container; returns (rc, output)."""
    r = subprocess.run([PODMAN, "exec", f"erp_{container}_1", "sh", "-c", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def psql(container, sql, db="postgres"):
    return pexec(container, f"psql -U postgres -d {db} -tAc \"{sql}\"")


def make_pdf(lines):
    """Minimal single-page PDF with a real text layer (Helvetica)."""
    esc = lambda t: t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = "BT /F1 11 Tf 14 TL 72 770 Td " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            f"<< /Length {len(content)} >>\nstream\n{content}\nendstream"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def upload(api, path, token, filename, content, ctype="application/pdf"):
    boundary = "----erpE2E" + secrets.token_hex(8)
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return http_raw("POST", api.url(path), body, {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Authorization": f"Bearer {token}", "Accept": "application/json"})


# ------------------------------------------------------ identity provider -----
def kc_admin_token():
    r = form_post(f"{KC_ADMIN}/realms/master/protocol/openid-connect/token", {
        "client_id": "admin-cli", "grant_type": "password",
        "username": "kcadmin", "password": read_secret("keycloak_admin_password")})
    must(r.status == 200, f"Keycloak admin login -> {r.status} {r.body[:200]}")
    return r.json()["access_token"]


def seed_sso_users():
    """Creates SSO users in the IdP (Keycloak = local Entra ID) with app roles."""
    try:
        tok = kc_admin_token()
    except (RuntimeError, OSError) as e:
        print(f"  ! SSO users skipped (identity provider not reachable: {e})")
        return
    creds = load_creds()
    base = f"{KC_ADMIN}/admin/realms/novacorp"
    for username, roles in SSO_USERS:
        key = f"sso:{username}"
        pw = creds.get(key) or ("Sso-" + secrets.token_urlsafe(12))
        found = http("GET", f"{base}/users?username={username}&exact=true", token=tok).json() or []
        if not found:
            r = http("POST", f"{base}/users", {
                "username": username, "email": f"{username}@novacorp.test", "firstName": "SSO",
                "lastName": username, "enabled": True, "emailVerified": True}, token=tok)
            must(r.status == 201, f"create IdP user {username} -> {r.status} {r.body[:200]}")
            found = http("GET", f"{base}/users?username={username}&exact=true", token=tok).json()
        uid = found[0]["id"]
        r = http("PUT", f"{base}/users/{uid}/reset-password",
                 {"type": "password", "value": pw, "temporary": False}, token=tok)
        must(r.status == 204, f"set IdP password {username} -> {r.status}")
        if roles:
            reps = [http("GET", f"{base}/roles/{name}", token=tok).json() for name in roles]
            http("POST", f"{base}/users/{uid}/role-mappings/realm", reps, token=tok)
        creds[key] = pw
    save_creds(creds)
    print(f"  identity provider users: {', '.join(u for u, _ in SSO_USERS)}")


def idp_token(api, username, password):
    """Resource-owner grant on the local-only erp-e2e client (stands in for the browser PKCE flow)."""
    r = form_post(f"{api.base}/sso/realms/novacorp/protocol/openid-connect/token", {
        "client_id": "erp-e2e", "grant_type": "password", "scope": "openid",
        "username": username, "password": password})
    return r.json()["access_token"] if r.status == 200 else None


def jwt_claims(token):
    import base64
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


# -------------------------------------------------------------- test groups ---
def test_invoices(s, api, tok, received_po_id, sku, vendor):
    print("-- supplier invoices (Blob storage + extraction + three-way match)")
    inv_no = f"INV-{secrets.token_hex(3).upper()}"
    good = make_pdf(["INVOICE", f"Vendor: {vendor['name']}", f"Invoice Number: {inv_no}",
                     f"PO Number: {received_po_id}", f"LINE {sku} 50 10.00", "Total: 500.00"])
    r = upload(api, f"/purchase-orders/{received_po_id}/invoices", tok, "invoice-ok.pdf", good)
    inv = r.json() or {}
    s.check("INV: matching invoice -> 201 MATCHED", r.status == 201 and inv.get("status") == "MATCHED",
            f"{r.status} {inv.get('status')} {inv.get('discrepancies')}")
    s.check("INV: fields extracted (number, PO ref, total 500.00)",
            inv.get("invoiceNumber") == inv_no and inv.get("poReference") == received_po_id
            and float(inv.get("invoiceTotal") or 0) == 500.0, f"extractor={inv.get('extractor')}")
    if inv.get("id"):
        d = http_raw("GET", api.url(f"/purchase-orders/{received_po_id}/invoices/{inv['id']}/file"),
                     headers={"Authorization": f"Bearer {tok}"})
        s.check("INV: PDF round-trips through Blob storage byte-for-byte",
                d.status == 200 and d.body == good.decode("ascii"),
                f"{d.status}, {len(d.body)} bytes")
    bad = make_pdf(["INVOICE", f"Invoice Number: {inv_no}-X", f"PO Number: {received_po_id}",
                    f"LINE {sku} 55 10.00", "Total: 550.00"])
    r = upload(api, f"/purchase-orders/{received_po_id}/invoices", tok, "invoice-overbilled.pdf", bad)
    inv = r.json() or {}
    s.check("INV: over-billed invoice -> NEEDS_REVIEW with reasons",
            inv.get("status") == "NEEDS_REVIEW" and any("total" in d for d in inv.get("discrepancies", [])),
            "; ".join(inv.get("discrepancies", [])))
    po2 = api.call("POST", "/purchase-orders", {"vendorId": vendor["id"], "lines": [
        {"itemId": api.call("GET", "/items?size=1", token=tok).json()["content"][0]["id"],
         "quantity": 5, "unitCost": 4}]}, tok).json()
    early = make_pdf(["INVOICE", f"PO Number: {po2['id']}", "Total: 20.00"])
    r = upload(api, f"/purchase-orders/{po2['id']}/invoices", tok, "invoice-early.pdf", early)
    s.check("INV: invoice before goods receipt -> NEEDS_REVIEW",
            (r.json() or {}).get("status") == "NEEDS_REVIEW" and any(
                "not received" in d for d in (r.json() or {}).get("discrepancies", [])))
    r = upload(api, f"/purchase-orders/{received_po_id}/invoices", tok, "not-a-pdf.pdf", b"MZ\x90\x00 fake exe", "application/pdf")
    s.check("INV: non-PDF content rejected (415)", r.status == 415, str(r.status))
    lst = api.call("GET", f"/purchase-orders/{received_po_id}/invoices", token=tok).json() or []
    s.check("INV: invoices listed for the PO", len(lst) >= 2, f"{len(lst)} invoices")


def test_edge(s, api):
    print("-- edge: WAF, TLS, security headers")
    r = http_raw("GET", f"{EDGE_TLS}/healthz", insecure_tls=True)
    s.check("EDGE: HTTPS listener serves traffic", r.status == 200 and r.body == "OK", str(r.status))
    try:
        with socket.create_connection(("localhost", 18443), timeout=5) as raw:
            with ssl._create_unverified_context().wrap_socket(raw, server_hostname="localhost") as tls:
                version = tls.version()
        s.check("EDGE: TLS 1.2+ negotiated", version in ("TLSv1.2", "TLSv1.3"), version)
    except OSError as e:
        s.check("EDGE: TLS 1.2+ negotiated", False, str(e))
    ctx = ssl.create_default_context()
    ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_1
    try:
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        with socket.create_connection(("localhost", 18443), timeout=5) as raw:
            ctx.wrap_socket(raw, server_hostname="localhost")
        s.check("EDGE: TLS 1.1 refused", False, "handshake succeeded")
    except (ssl.SSLError, OSError, ValueError):
        s.check("EDGE: TLS 1.1 refused", True)
    home = http_raw("GET", f"{api.base}/")
    h = {k.lower(): v for k, v in home.headers.items()}
    s.check("EDGE: SPA served with CSP, X-Frame-Options DENY, nosniff",
            "content-security-policy" in h and h.get("x-frame-options") == "DENY"
            and h.get("x-content-type-options") == "nosniff")
    s.check("EDGE: server version not disclosed", h.get("server", "nginx") == "nginx", h.get("server"))
    attacks = {
        "SQL injection": "/api/v1/items?search=1%27%20OR%20%271%27%3D%271",
        "cross-site scripting": "/api/v1/items?q=%3Cscript%3Ealert(document.cookie)%3C%2Fscript%3E",
        "path traversal / LFI": "/api/v1/items?file=..%2F..%2F..%2Fetc%2Fpasswd",
        "OS command injection": "/api/v1/items?host=127.0.0.1%3Bcat%20%2Fetc%2Fpasswd",
    }
    for name, path in attacks.items():
        r = http_raw("GET", f"{api.base}{path}")
        s.check(f"EDGE: WAF blocks {name}", r.status == 403, str(r.status))
    s.check("EDGE: IdP admin console not exposed publicly",
            http_raw("GET", f"{api.base}/sso/admin/master/console/").status == 403)


def test_load_balancing(s, api, tok):
    print("-- load balancing across api-gateway replicas")
    served = [api.call("GET", "/items?size=1", token=tok).headers.get("X-Served-By") for _ in range(20)]
    s.check("LB: traffic spread over both gateway replicas", {"gw-a", "gw-b"} <= set(served),
            f"gw-a={served.count('gw-a')} gw-b={served.count('gw-b')}")
    if not PODMAN:
        print("  [SKIP] LB failover (podman not available)")
        return
    subprocess.run([PODMAN, "stop", "-t", "5", "erp_api-gateway-a_1"], capture_output=True)
    try:
        res = [api.call("GET", "/items?size=1", token=tok, retry_429=False) for _ in range(20)]
        s.check("LB: gateway replica down -> zero failed requests", all(r.status == 200 for r in res),
                str(sorted({r.status for r in res})))
        s.check("LB: surviving replica served everything",
                {r.headers.get("X-Served-By") for r in res} == {"gw-b"})
    finally:
        subprocess.run([PODMAN, "start", "erp_api-gateway-a_1"], capture_output=True)
    deadline, back = time.time() + 90, False
    while time.time() < deadline and not back:
        back = "gw-a" in {api.call("GET", "/items?size=1", token=tok).headers.get("X-Served-By") for _ in range(4)}
        if not back:
            time.sleep(3)
    s.check("LB: recovered replica rejoins the pool", back)


def test_sso(s, api):
    print("-- single sign-on (Keycloak = local Entra ID)")
    disc = http("GET", f"{api.base}/sso/realms/novacorp/.well-known/openid-configuration").json() or {}
    s.check("SSO: OIDC discovery via the edge",
            disc.get("issuer") == "http://localhost:18090/sso/realms/novacorp", disc.get("issuer"))
    creds = load_creds()
    if "sso:sso-admin" not in creds:
        s.check("SSO: identity provider users seeded", False, "run `seed` first")
        return
    for username, expected in (("sso-admin", {"ROLE_ADMIN", "ROLE_USER"}), ("sso-user", {"ROLE_USER"})):
        idp = idp_token(api, username, creds[f"sso:{username}"])
        r = api.call("POST", "/auth/sso/exchange", {"accessToken": idp or "missing"})
        roles = set(jwt_claims(r.json()["accessToken"]).get("roles", [])) if r.status == 200 else set()
        s.check(f"SSO: {username} exchanged for ERP token with {sorted(expected)}",
                r.status == 200 and roles == expected, f"{r.status} {sorted(roles)}")
        if r.status == 200:
            s.check(f"SSO: {username} ERP token works on the API",
                    api.call("GET", "/items?size=1", token=r.json()["accessToken"]).status == 200)
    idp = idp_token(api, "sso-noroles", creds["sso:sso-noroles"])
    s.check("SSO: IdP user without an ERP app role refused (403)",
            api.call("POST", "/auth/sso/exchange", {"accessToken": idp or "x"}).status == 403)
    admin_idp = idp_token(api, "sso-admin", creds["sso:sso-admin"])
    tampered = admin_idp[:-4] + ("AAAA" if not admin_idp.endswith("AAAA") else "BBBB")
    s.check("SSO: tampered IdP token rejected (401)",
            api.call("POST", "/auth/sso/exchange", {"accessToken": tampered}).status == 401)
    erp_tok = api.call("POST", "/auth/login", {"username": "seed-user-01",
                                               "password": creds["seed-user-01"]}).json()["accessToken"]
    s.check("SSO: ERP-issued token is not accepted as an IdP token (401)",
            api.call("POST", "/auth/sso/exchange", {"accessToken": erp_tok}).status == 401)
    r = api.call("POST", "/auth/login", {"username": "sso-admin", "password": creds["sso:sso-admin"]})
    s.check("SSO: SSO account cannot use local password login", r.status == 401, str(r.status))
    r = api.call("POST", "/auth/login", {"username": "admin", "password": "Passw0rd!"})
    s.check("SEC: published bootstrap admin password no longer works", r.status in (401, 403), str(r.status))


def test_infrastructure(s):
    print("-- network isolation, data tier, secrets (podman)")
    closed = []
    for port in (5432, 6379, 9092, 10000, 4317, 4318, 8080, 18080, 18081, 18082, 18083, 18084, 18085, 18086, 18087):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except OSError:
            closed.append(port)
    s.check("NET: only the edge (and loopback admin UIs) are reachable from the host",
            len(closed) == 15, f"open: {sorted(set((5432, 6379, 9092, 10000, 4317, 4318, 8080, 18080, 18081, 18082, 18083, 18084, 18085, 18086, 18087)) - set(closed))}")
    if not PODMAN:
        print("  [SKIP] container-level checks (podman not available)")
        return
    rc, _ = pexec("postgres", "wget -q -T 3 -O /dev/null http://example.com")
    s.check("NET: data tier has no internet egress", rc != 0)
    rc, _ = pexec("identity-service", "wget -q -T 3 -O /dev/null http://example.com")
    s.check("NET: application tier has no internet egress", rc != 0)
    rc, out = pexec("edge", "nslookup postgres 2>&1 || true")
    s.check("NET: edge cannot even resolve the database", "can't find" in out or "NXDOMAIN" in out or rc != 0,
            out.splitlines()[-1] if out else "")

    rc, out = pexec("postgres", "psql 'host=127.0.0.1 user=postgres dbname=postgres sslmode=disable' -c 'select 1' 2>&1")
    s.check("DB: plaintext TCP connections rejected (TLS required)", rc != 0 and "no encryption" in out,
            out.splitlines()[-1] if out else "")
    rc, out = psql("postgres", "select count(*) filter (where s.ssl), count(*) filter (where not s.ssl) "
                               "from pg_stat_activity a join pg_stat_ssl s using (pid) "
                               "where a.backend_type = 'client backend' and a.client_addr is not null")
    tls, plain = (out.split("|") + ["?", "?"])[:2]
    s.check("DB: every application connection uses TLS", plain == "0" and tls not in ("0", "?"),
            f"tls={tls} plaintext={plain}")
    rc, out = pexec("postgres", "PGPASSWORD=$(cat /run/secrets/pg_identity_password) psql "
                                "'host=127.0.0.1 dbname=finance_db user=identity_user sslmode=require' -c 'select 1' 2>&1")
    s.check("DB: per-service roles are isolated (identity_user cannot open finance_db)",
            rc != 0 and "permission denied" in out, out.splitlines()[-1] if out else "")
    _, out = psql("postgres", "select state || '/' || sync_state from pg_stat_replication where application_name = 'standby_1'")
    s.check("DB: standby is streaming from the primary", out.startswith("streaming"), out)
    _, out = psql("postgres-standby", "select pg_is_in_recovery()")
    s.check("DB: standby is a read-only hot standby", out == "t", out)
    _, lsn = psql("postgres", "select pg_current_wal_lsn()")
    caught_up, deadline = "f", time.time() + 15
    while caught_up != "t" and time.time() < deadline:
        _, caught_up = psql("postgres-standby", f"select pg_last_wal_replay_lsn() >= '{lsn}'::pg_lsn")
        time.sleep(0.5)
    s.check("DB: standby replays primary WAL within 15s (RPO ~ 0)", caught_up == "t")

    secret_values = []
    for name in os.listdir(SECRETS_DIR):
        val = read_secret(name)
        if len(val) >= 12:
            secret_values.append(val)
    leaks = []
    names = subprocess.run([PODMAN, "ps", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split()
    for c in [n for n in names if n.startswith("erp_")]:
        env = json.loads(subprocess.run([PODMAN, "inspect", c, "--format", "{{json .Config.Env}}"],
                                        capture_output=True, text=True).stdout or "[]")
        for kv in env:
            if any(v in kv for v in secret_values):
                leaks.append(f"{c}:{kv.split('=')[0]}")
    s.check("SECRET: no secret value appears in any container's environment", not leaks, ", ".join(leaks))
    rc, out = pexec("identity-service", "ls /run/secrets")
    s.check("SECRET: secrets mounted as files (Key Vault secret-volume pattern)",
            "DB_PASSWORD" in out and "JWT_SECRET" in out, out.replace("\n", " "))
    _, out = pexec("redis", "redis-cli ping 2>&1")
    s.check("SECRET: Redis refuses unauthenticated clients", "NOAUTH" in out, out)
    rc, out = pexec("kafka", "timeout 25 /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --list "
                             "--command-config /dev/null 2>&1 | tail -3", timeout=60)
    s.check("SECRET: Kafka refuses clients without SASL credentials",
            "sales-events" not in out, out.splitlines()[-1] if out else "no topics returned")


def test_observability(s):
    print("-- observability (OpenTelemetry -> Grafana / Tempo)")
    pw = read_secret("grafana_admin_password")
    import base64
    auth = {"Authorization": "Basic " + base64.b64encode(f"admin:{pw}".encode()).decode(), "Accept": "application/json"}
    default = {"Authorization": "Basic " + base64.b64encode(b"admin:admin").decode()}
    s.check("OBS: Grafana default admin/admin password disabled",
            http_raw("GET", f"{GRAFANA}/api/datasources", headers=default).status == 401)
    ds = http_raw("GET", f"{GRAFANA}/api/datasources", headers=auth)
    tempo = next((d for d in (ds.json() or []) if d.get("type") == "tempo"), None) if ds.status == 200 else None
    if not tempo:
        s.check("OBS: Tempo data source available", False, f"{ds.status}")
        return
    proxy = f"{GRAFANA}/api/datasources/proxy/uid/{tempo['uid']}"
    found, trace_services = {}, set()
    for svc in ("api-gateway", "sales-service", "inventory-service", "procurement-service", "finance-service"):
        q = urllib.parse.quote(f"service.name={svc}")
        r = http_raw("GET", f"{proxy}/api/search?tags={q}&limit=20&start={int(time.time()) - 3600}&end={int(time.time())}",
                     headers=auth)
        found[svc] = len((r.json() or {}).get("traces", [])) if r.status == 200 else 0
    s.check("OBS: traces exported by gateway and domain services", all(found.values()), str(found))
    q = urllib.parse.quote("service.name=sales-service")
    r = http_raw("GET", f"{proxy}/api/search?tags={q}&limit=20&start={int(time.time()) - 3600}&end={int(time.time())}",
                 headers=auth)
    for t in (r.json() or {}).get("traces", [])[:10]:
        tr = http_raw("GET", f"{proxy}/api/traces/{t['traceID']}", headers=auth).json() or {}
        for batch in tr.get("batches", []) + tr.get("resourceSpans", []):
            for attr in batch.get("resource", {}).get("attributes", []):
                if attr.get("key") == "service.name":
                    trace_services.add(attr.get("value", {}).get("stringValue"))
        if len(trace_services) >= 3:
            break
    s.check("OBS: one distributed trace spans gateway -> sales -> inventory",
            {"api-gateway", "sales-service", "inventory-service"} <= trace_services, str(sorted(trace_services)))


# ------------------------------------------------------------------ main -----
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["seed", "test", "all", "accounts"])
    p.add_argument("--base-url", default=os.environ.get("ERP_BASE_URL", "http://localhost:18090"))
    p.add_argument("--accounts", type=int, default=40)
    p.add_argument("--origin", default="http://localhost:18090")
    p.add_argument("--tester-password", default=os.environ.get("ERP_TESTER_PASSWORD"),
                   help="optional password for fixed qa-* human-tester accounts (never commit to Git)")
    p.add_argument("--allow-remote", action="store_true",
                   help="allow a non-localhost target (never production)")
    a = p.parse_args()

    if a.command == "accounts":
        print_tester_accounts()
        return

    host = urllib.parse.urlparse(a.base_url).hostname
    if host not in ("localhost", "127.0.0.1") and not a.allow_remote:
        sys.exit(f"refusing to seed/test non-local target {a.base_url} without --allow-remote")
    api = Api(a.base_url)
    try:
        if a.command in ("seed", "all"):
            seed(api, a.accounts, tester_pw=a.tester_password)
        if a.command in ("test", "all"):
            sys.exit(test(api, a.accounts, a.origin))
    except RuntimeError as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
