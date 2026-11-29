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
    "pad": "0.2",
    "nodesep": "0.28",
    "ranksep": "0.55",
    "bgcolor": "white",
    "fontsize": "14",
    "fontname": "Helvetica Neue",
}

with Diagram(
    "NovaCorp ERP (2,000 Users) — Production Azure Architecture (All 8 Microservices)",
    filename="architecture-diagram",
    outformat="png",
    show=False,
    direction="LR",
    graph_attr=graph_attr,
):
    users = Users("NovaCorp Staff\n(2,000 Users)")
    entra = ActiveDirectory("Microsoft Entra ID\n(SSO, MFA, RBAC)")
    ci = GithubActions("GitHub Actions\n(OIDC CI/CD)")

    with Cluster("Global Edge Tier (Public)", graph_attr={"bgcolor": "#FEF9E7", "pencolor": "#D4AC0D", "style": "rounded"}):
        frontdoor = FrontDoors("Azure Front Door\n+ WAF + DDoS")
        swa = StaticApps("Static Web Apps\n(React Frontend)")

    with Cluster("Azure Region: Southeast Asia (Multi-AZ: AZ1 + AZ2)", graph_attr={"bgcolor": "#F4F6F7", "pencolor": "#5D6D7E", "style": "rounded"}):
        acr = ContainerRegistries("Azure Container\nRegistry (Basic)")
        appins = ApplicationInsights("Application Insights\n(/actuator/prometheus)")
        mon = LogAnalyticsWorkspaces("Log Analytics +\nAzure Monitor")

        with Cluster("Azure Virtual Network (VNet 10.0.0.0/16) + NSGs", graph_attr={"bgcolor": "#EBF5FB", "pencolor": "#2E86C1", "style": "rounded"}):
            with Cluster("Compute Subnet (10.0.0.0/23) — Azure Container Apps (Zone-Redundant, KEDA 1..20)", graph_attr={"bgcolor": "#E8F8F5", "pencolor": "#16A085", "style": "rounded"}):
                gw = ContainerApps("api-gateway :8080\n(JWT + Strip/Inject\nX-Tenant-Id/X-Roles)")

                with Cluster("Internal-Only ERP Microservices (No Public Ingress)", graph_attr={"bgcolor": "#FFFFFF", "pencolor": "#117A65", "style": "dashed"}):
                    identity = ContainerApps("identity-service\n:8081 (identity_db)")
                    master = ContainerApps("master-data-service\n:8084 (master_data_db)")
                    inventory = ContainerApps("inventory-service\n:8082 (inventory_db)")
                    sales = ContainerApps("sales-service\n:8083 (sales_db)")
                    procurement = ContainerApps("procurement-service\n:8086 (procurement_db)")
                    finance = ContainerApps("finance-service\n:8087 (finance_db)")
                    reporting = ContainerApps("reporting-service\n:8085 (reporting_db)")

                mi = ManagedIdentities("Managed Identity\n(Passwordless RBAC)")

            with Cluster("Private Data & Messaging Subnet (10.0.2.0/24) — Private Endpoints ONLY", graph_attr={"bgcolor": "#FDEDEC", "pencolor": "#C0392B", "style": "rounded"}):
                pg = DatabaseForPostgresqlServers("Azure PostgreSQL Flexible\n(7 Isolated DBs, Multi-AZ HA\n+ Read Replica + 35d PITR)")
                redis = CacheForRedis("Azure Cache for Redis\n(Per-User Rate Limit\n+ Inventory Cache)")
                eh = EventHubs("Azure Event Hubs (Kafka)\nsales / procurement /\ninventory-events")
                blob = BlobStorage("Azure Blob Storage\n(Private PDF Invoices\nNo Public Access)")
                kv = KeyVaults("Azure Key Vault\n(JWT + DB Secrets)")

        ai = CognitiveServices("Azure AI Doc Intelligence\n(Optional: Invoice OCR)")

    # 1-3: Edge, Auth & Frontend
    users >> Edge(label="1. HTTPS TLS 1.2+", color="#1F618D", style="bold") >> frontdoor
    users >> Edge(label="2. OIDC/SSO", color="#7D3C98", style="dashed") >> entra
    frontdoor >> Edge(label="3a. SPA", color="#1F618D") >> swa
    frontdoor >> Edge(label="3b. /api/v1/*", color="#1F618D", style="bold") >> gw

    # 4: Gateway -> All 7 Internal Microservices + Redis Rate Limiter
    gw >> Edge(label="4a. Rate Limit", color="#D35400") >> redis
    gw >> Edge(color="#117A65") >> [identity, master, inventory, sales, procurement, finance, reporting]

    # 5: Synchronous Internal Calls & Private PostgreSQL
    sales >> Edge(style="dotted", color="#117A65") >> [inventory, master]
    procurement >> Edge(style="dotted", color="#117A65") >> inventory
    [identity, master, inventory, sales, procurement, finance, reporting] >> Edge(color="#C0392B") >> pg
    inventory >> Edge(color="#D35400") >> redis

    # 6: Kafka / Event Hubs Async Flows (Producers -> Event Hubs -> Consumers)
    [sales, procurement, inventory] >> Edge(label="6a. Publish", color="#884EA0") >> eh
    eh >> Edge(label="6b. Consume", color="#884EA0", style="dashed") >> [finance, reporting]

    # 7: Private Blob Storage + Optional AI OCR
    [finance, procurement] >> Edge(label="7. PDFs", color="#2874A6") >> blob
    procurement >> Edge(label="AI OCR (Opt.)", color="#2E4053", style="dotted") >> ai

    # 8-9: Managed Identity -> Key Vault, Observability, CI/CD
    gw >> Edge(label="8. Secrets", color="#7D3C98", style="dashed") >> mi >> Edge(style="dashed", color="#7D3C98") >> kv
    identity >> Edge(style="dashed", color="#7D3C98") >> mi
    gw >> Edge(label="9. Telemetry", color="#566573", style="dotted") >> appins >> Edge(style="dotted", color="#566573") >> mon
    ci >> Edge(label="CI/CD: az acr build", color="#1E8449", style="bold") >> acr >> Edge(label="AcrPull (MI)", color="#1E8449") >> gw
