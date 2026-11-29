from diagrams import Cluster, Diagram, Edge
from diagrams.azure.analytics import EventHubs
from diagrams.azure.compute import ContainerApps, ContainerRegistries
from diagrams.azure.database import CacheForRedis, DatabaseForPostgresqlServers
from diagrams.azure.identity import ActiveDirectory, ManagedIdentities
from diagrams.azure.ml import CognitiveServices
from diagrams.azure.monitor import ApplicationInsights, LogAnalyticsWorkspaces
from diagrams.azure.network import FrontDoors
from diagrams.azure.security import KeyVaults
from diagrams.azure.storage import BlobStorage
from diagrams.azure.web import StaticApps
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import Users

graph_attr = {
    "dpi": "300",
    "pad": "0.25",
    "nodesep": "0.40",
    "ranksep": "0.60",
    "bgcolor": "white",
    "fontsize": "14",
    "fontname": "Helvetica Neue",
}

with Diagram(
    "NovaCorp ERP (2,000 Users) — Production Azure Architecture",
    filename="architecture-diagram",
    outformat="png",
    show=False,
    direction="LR",
    graph_attr=graph_attr,
):
    users = Users("NovaCorp Staff\n(2,000 Employees)")
    entra = ActiveDirectory("Microsoft Entra ID\n(SSO, MFA, RBAC)")
    ci = GithubActions("GitHub Actions\n(OIDC CI/CD + Scan)")

    with Cluster("Global Edge Tier (Public)", graph_attr={"bgcolor": "#FEF9E7", "pencolor": "#D4AC0D", "style": "rounded"}):
        frontdoor = FrontDoors("Azure Front Door\n+ WAF + DDoS + TLS")
        swa = StaticApps("Azure Static Web Apps\n(React Frontend SPA)")

    with Cluster("Azure Region: Southeast Asia (Multi-AZ: AZ1 + AZ2)", graph_attr={"bgcolor": "#F4F6F7", "pencolor": "#5D6D7E", "style": "rounded"}):
        acr = ContainerRegistries("Azure Container\nRegistry (Basic)")
        mon = LogAnalyticsWorkspaces("Log Analytics +\nAzure Monitor")
        appins = ApplicationInsights("Application Insights\n(Traces & Alerts)")

        with Cluster("Azure Virtual Network (VNet 10.0.0.0/16) + NSGs", graph_attr={"bgcolor": "#EBF5FB", "pencolor": "#2E86C1", "style": "rounded"}):
            with Cluster("Compute Subnet (10.0.0.0/23) — Azure Container Apps (Zone-Redundant, KEDA 1..20)", graph_attr={"bgcolor": "#E8F8F5", "pencolor": "#16A085", "style": "rounded"}):
                gw = ContainerApps("API Gateway\n(JWT + Rate Limit)")
                core_svcs = ContainerApps("Core ERP Services\nIdentity · Inventory\nMaster Data")
                biz_svcs = ContainerApps("Business Services\nSales · Procurement\nFinance · Reporting")
                mi = ManagedIdentities("Managed Identity\n(Passwordless RBAC)")

            with Cluster("Private Data & Integration Subnet (10.0.2.0/24) — Private Endpoints ONLY (No Public IP)", graph_attr={"bgcolor": "#FDEDEC", "pencolor": "#C0392B", "style": "rounded"}):
                pg = DatabaseForPostgresqlServers("Azure PostgreSQL Flexible\n(Per-Service DBs, Multi-AZ HA\n+ Read Replica + PITR)")
                redis = CacheForRedis("Azure Cache for Redis\n(Rate Limit + Sessions)")
                eh = EventHubs("Azure Event Hubs\n(Kafka API — Async Events)")
                blob = BlobStorage("Azure Blob Storage\n(Private PDF Invoices\nAES-256, No Public Access)")
                kv = KeyVaults("Azure Key Vault\n(JWT/DB Secrets + Certs)")

        ai = CognitiveServices("Azure AI Doc Intelligence\n(Optional: Invoice OCR)")

    # Numbered End-to-End Request Flow
    users >> Edge(label="1. HTTPS (TLS 1.2+)", color="#1F618D", style="bold") >> frontdoor
    users >> Edge(label="2. OIDC/SSO", color="#7D3C98", style="dashed") >> entra
    frontdoor >> Edge(label="3a. SPA Assets", color="#1F618D") >> swa
    frontdoor >> Edge(label="3b. /api/v1/*", color="#1F618D", style="bold") >> gw

    gw >> Edge(label="4a. Rate Limit", color="#D35400") >> redis
    gw >> Edge(label="4b. Auth/Inv/Master", color="#117A65") >> core_svcs
    gw >> Edge(label="4c. Sales/Fin/Proc/Rep", color="#117A65") >> biz_svcs

    core_svcs >> Edge(label="5. Private TLS", color="#C0392B") >> pg
    biz_svcs >> Edge(label="5. Private TLS", color="#C0392B") >> pg
    biz_svcs >> Edge(label="6. Kafka Events", color="#884EA0") >> eh
    eh >> Edge(label="6b. Async Consume", color="#884EA0", style="dashed") >> core_svcs
    biz_svcs >> Edge(label="7. Private Blob", color="#2874A6") >> blob
    biz_svcs >> Edge(label="AI OCR (Opt.)", color="#2E4053", style="dotted") >> ai

    # Security, Identity & Observability
    gw >> Edge(label="8. Secrets (RBAC)", color="#7D3C98", style="dashed") >> mi >> Edge(style="dashed", color="#7D3C98") >> kv
    core_svcs >> Edge(style="dashed", color="#7D3C98") >> mi
    gw >> Edge(label="9. Logs/Traces", color="#566573", style="dotted") >> appins >> Edge(style="dotted", color="#566573") >> mon

    # CI/CD Flow
    ci >> Edge(label="CI/CD: az acr build", color="#1E8449", style="bold") >> acr >> Edge(label="AcrPull (MI)", color="#1E8449") >> gw
