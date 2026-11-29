"""Renders architecture/architecture-diagram.png (NovaCorp ERP target production topology).

Usage (from the architecture/ folder):
    python3 -m venv .venv && .venv/bin/pip install diagrams   # needs Graphviz `dot` on PATH
    .venv/bin/python generate_diagram.py
"""

from diagrams import Cluster, Diagram, Edge
from diagrams.azure.aimachinelearning import FormRecognizers
from diagrams.azure.analytics import EventHubs
from diagrams.azure.compute import ContainerApps, ContainerRegistries
from diagrams.azure.databases import AzureDatabasePostgresqlServer, CacheRedis
from diagrams.azure.identity import ActiveDirectory, ManagedIdentities
from diagrams.azure.managementgovernance import Alerts
from diagrams.azure.monitor import ApplicationInsights, LogAnalyticsWorkspaces
from diagrams.azure.network import DNSPrivateZones
from diagrams.azure.networking import (
    FrontDoorAndCDNProfiles,
    Nat,
    PrivateLinkService,
)
from diagrams.azure.security import KeyVaults
from diagrams.azure.storage import StorageAccounts
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import Users

FONT = "Helvetica Neue"

# Edge colours: keep in sync with the legend in architecture-notes.typ
PUBLIC = "#1F618D"    # public HTTPS ingress
EAST_WEST = "#117A65" # internal service-to-service HTTP (ACA env, mTLS)
DATA = "#C0392B"      # private data plane via Private Endpoint
EVENTS = "#7D3C98"    # Kafka events (Event Hubs)
IDENTITY = "#B9770E"  # Entra ID / Managed Identity / Key Vault
OBS = "#566573"       # telemetry
CICD = "#1E8449"      # CI/CD supply chain


def cluster(label, bg, pen, style="rounded", **extra):
    attrs = {"bgcolor": bg, "pencolor": pen, "style": style, "fontname": FONT,
             "fontsize": "13", "labeljust": "l", "penwidth": "1.6"}
    attrs.update(extra)
    return Cluster(label, graph_attr=attrs)


def edge(label="", color="#333333", style="solid", **kw):
    return Edge(label=label, color=color, style=style, fontcolor=color,
                fontname=FONT, fontsize="12", penwidth="1.8", **kw)


graph_attr = {
    "dpi": "200",
    "pad": "0.3",
    "nodesep": "0.45",
    "ranksep": "1.0",
    "splines": "spline",
    "bgcolor": "white",
    "fontname": FONT,
    "fontsize": "22",
    "labelloc": "t",
    "newrank": "true",
}
node_attr = {"fontname": FONT, "fontsize": "12"}

with Diagram(
    "NovaCorp ERP - Target Production Architecture on Microsoft Azure (Southeast Asia, 3 Availability Zones)",
    filename="architecture-diagram",
    outformat="png",
    show=False,
    direction="LR",
    graph_attr=graph_attr,
    node_attr=node_attr,
):
    users = Users("NovaCorp staff\n2,000 employees, multi-site")
    entra = ActiveDirectory("Microsoft Entra ID\nSSO + MFA + Conditional Access\nERP app roles")
    gha = GithubActions("GitHub Actions\nOIDC federation (no secrets)\nTrivy + gitleaks")

    with cluster("PUBLIC EDGE (only internet-facing entry point)", "#FEF9E7", "#D4AC0D"):
        afd = FrontDoorAndCDNProfiles("Azure Front Door Premium\nTLS 1.2+ termination, DDoS (L3/4)\nWAF: OWASP DRS + bot + rate rules")

    with cluster("Azure Region: Southeast Asia  |  Resource Group rg-novacorp-erp-prod", "#F4F6F7", "#5D6D7E"):

        with cluster("Shared platform services (Entra-authenticated, no public data path)", "#FDFEFE", "#AEB6BF", style="rounded,dashed", labeljust="r"):
            acr = ContainerRegistries("Azure Container Registry\nStandard, admin user off\nSHA-tagged immutable images")
            kv = KeyVaults("Azure Key Vault\nRBAC, purge protection\nDB / JWT / SAS secrets")
            mi = ManagedIdentities("User-assigned\nManaged Identities\n(1 per service)")
            appi = ApplicationInsights("Application Insights\nOpenTelemetry traces")
            law = LogAnalyticsWorkspaces("Log Analytics\nworkspace")
            alerts = Alerts("Azure Monitor alerts\n+ Cost budgets\n-> on-call")

        with cluster("VNet vnet-erp-prod  10.20.0.0/16   (NSG on every subnet, private DNS zones)", "#EBF5FB", "#2E86C1"):
            pls = PrivateLinkService("Private Link\n(Front Door origin,\nno public IP)")
            dns = DNSPrivateZones("Private DNS zones\nprivatelink.*")
            nat = Nat("NAT Gateway\nfixed outbound IP\n(snet-aca egress)")

            with cluster("snet-aca 10.20.0.0/23  -  Container Apps Environment: internal-only, zone-redundant AZ1/AZ2/AZ3, KEDA  |  NSG: 443 from Private Link only",
                         "#E8F8F5", "#16A085"):
                fe = ContainerApps("frontend\nReact SPA on nginx\nmin 2 replicas")
                gw = ContainerApps("api-gateway\nJWT verify, tenant headers,\nRedis rate limit, min 2")
                core = ContainerApps("identity | master-data\ninventory | sales | procurement\nHTTP autoscale 1 -> 10")
                consumers = ContainerApps("finance | reporting\nKafka consumers\nlag autoscale 1 -> 6")

            with cluster("snet-pe 10.20.4.0/24  -  Private Endpoints only, public access DISABLED  |  NSG: 5432 / 10000 / 9093 / 443 from snet-aca only",
                         "#FDEDEC", "#C0392B"):
                with cluster("Azure Database for PostgreSQL Flexible Server  GP D2ds_v5", "#FFFFFF", "#C0392B",
                             style="rounded,dashed"):
                    with cluster("AZ 1", "#FADBD8", "#C0392B"):
                        pg1 = AzureDatabasePostgresqlServer("Primary\n7 databases,\n1 least-privilege role each")
                    with cluster("AZ 2", "#FADBD8", "#C0392B"):
                        pg2 = AzureDatabasePostgresqlServer("Zone-redundant\nstandby (sync)")
                redis = CacheRedis("Azure Managed Redis\nBalanced, HA\n(rate-limit buckets)")
                eh = EventHubs("Azure Event Hubs Standard\nKafka endpoint 9093 SASL_SSL\nsales / procurement / inventory")
                blob = StorageAccounts("Azure Storage (Blob, ZRS)\ninvoices + reports\nsoft delete + versioning")
                docint = FormRecognizers("Azure AI Document\nIntelligence (invoice)\nOPTIONAL AI")

    # ---- numbered request path -------------------------------------------------------
    users >> edge("1  sign-in OIDC + MFA", IDENTITY, "dashed") >> entra
    users >> edge("2  HTTPS 443", PUBLIC, "bold") >> afd
    afd >> edge("3  Private Link", PUBLIC, "bold") >> pls
    pls >> edge("4a  /*", PUBLIC) >> fe
    pls >> edge("4b  /api/v1/*", PUBLIC, "bold") >> gw
    gw >> edge("5  token bucket", DATA) >> redis
    gw >> edge("6  HTTP (env mTLS)", EAST_WEST, "bold") >> core
    gw >> edge("6", EAST_WEST) >> consumers
    core >> edge("7  JDBC TLS", DATA, "bold") >> pg1
    consumers >> edge("7", DATA) >> pg1
    pg1 >> edge("sync replication\nauto-failover", DATA, "dashed") >> pg2
    core >> edge("8  publish events", EVENTS, "bold") >> eh
    eh >> edge("9  consume", EVENTS, "dashed", constraint="false") >> consumers
    core >> edge("10  invoice PDFs", DATA) >> blob
    blob >> edge("11  extract (opt.)", "#2E4053", "dotted") >> docint

    # ---- identity, secrets, networking plumbing --------------------------------------
    gw >> edge("12  Key Vault refs", IDENTITY, "dashed") >> mi
    mi >> edge("Key Vault Secrets User", IDENTITY, "dashed") >> kv
    core >> edge("13  OpenTelemetry", OBS, "dotted") >> appi
    appi >> edge("", OBS, "dotted") >> law
    law >> edge("", OBS, "dotted") >> alerts
    afd >> Edge(style="invis") >> dns
    afd >> Edge(style="invis") >> nat

    # ---- supply chain --------------------------------------------------------------------
    gha >> edge("A  build + scan + push", CICD, "bold") >> acr
    acr >> edge("B  AcrPull via MI", CICD) >> gw
