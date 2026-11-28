# NovaCorp ERP - Azure Architecture Challenge (Final Stage)

Welcome to the **Final Stage: Azure Architecture Challenge**. Read this document thoroughly before you start building.

> [!NOTE]
> **How this challenge works:** We are not giving you a step-by-step tutorial. The prompts in this guide point you toward the right architectural questions. Deciding what to design, why it fits, and how to defend your trade-offs is your job as an engineer.

## 1. The Scenario

**NovaCorp** is a manufacturing enterprise with roughly **2,000 employees** operating across multiple sites. The company is migrating to a cloud-native **Enterprise Resource Planning (ERP)** platform covering core modules like **Inventory, HR, and Finance**.

Leadership has laid out four clear constraints:

- **Strict Data Protection:** Employee PII and financial ledgers are highly sensitive. Any unauthorized access or data leak is a critical business risk.
- **Spiky Traffic & Tight Budget:** System load surges heavily during month-end closing and stays low the rest of the month. Your infrastructure budget is limited.
- **High Availability (HA):** Floor staff and back-office teams depend on the ERP all day. Unplanned downtime directly halts operations.
- **Practical AI (Optional):** Management is open to AI capabilities, but only if they solve a real operational bottleneck rather than adding complexity for its own sake.

**Your Objective:** Architect the complete production solution on **Microsoft Azure**, then validate your design by deploying a **working thin slice** into your live Azure environment.

## 2. Challenge Schedule (4 Hours Total)

| Time | Phase | Deliverable / Activity |
| :--- | :--- | :--- |
| **0:00 - 0:10** | **Kickoff** | Review this guide, align on architecture strategy, and divide team roles |
| **0:10 - 2:00** | **Part A: Architecture Design** | Produce a **1-page Architecture Diagram** and a **1-page Architecture Notes Sheet** |
| **2:00 - 2:10** | **Design Freeze & Break** | Your diagram is **locked and collected**. No edits are permitted after 2:00 |
| **2:10 - 3:40** | **Part B: Implementation** | Deploy a working thin slice on Azure (CI/CD + live proof points) |
| **3:40 - 4:00** | **Verification & Prep** | Run final checks, fill out the **Built Status Sheet**, and prep your demo |
| **After 4:00** | **Judges' Review** | **8-minute presentation** followed by **4 minutes of technical Q&A** |

## 3. Part A - Architecture Design (2 Hours)

**What to Submit:**

1. **Architecture Diagram** *(1 page, locked at the 2:00 mark)*
2. **Architecture Notes Sheet** *(1 page)*

### Architecture Prompts for Your Diagram

Walk through the lifecycle of a single user request, from the browser to the data tier and back, and make sure your diagram answers these engineering questions:

- **Ingress & Edge Security:** How do users enter the platform? What sits between the public internet and your compute tier, and how do you mitigate common web exploits (e.g., WAF, DDoS, TLS termination)?
- **Network Segmentation:** Which endpoints must be public-facing, and which resources must stay completely isolated? How do you structure your VNets, subnets, NSGs, and private endpoints so internal services never traverse the public internet?
- **Identity & Access Management (IAM):** How do end users authenticate (e.g., Entra ID / SSO / RBAC)? How do backend services authenticate with databases and storage without hardcoding credentials (e.g., Managed Identities)?
- **Secrets & Encryption:** Where do connection strings, certificates, and API keys live (e.g., Azure Key Vault)? How is data encrypted both **at rest** and **in transit**?
- **Compute Platform:** Where do your containers run, and why is that service (e.g., Azure Container Apps, AKS, or App Service) the right trade-off for this workload and budget?
- **Data & Blob Storage:** How do you separate transactional ERP data (relational DB) from unstructured files like PDF invoices, reports, and uploads (object storage)?
- **Observability:** How will you track latency, throughput, and errors in real time and alert on-call engineers before users notice degradation?
- **CI/CD & Container Registry:** How does code move safely from a developer's laptop to production? Where are container images built, scanned, and stored?
- **Resilience & Disaster Recovery (DR):** How does the system survive a single instance crash, an Availability Zone (AZ) outage, or accidental data deletion (backups, point-in-time restore, RPO/RTO)?
- **Elastic Scaling & FinOps:** How does your architecture autoscale to absorb month-end spikes without paying for idle peak capacity all month?
- **AI Integration (Optional):** Is there a clear, high-ROI ERP workflow where AI adds real value? If not, leave it out.

### Diagram Quality Standards

- [ ] Use **official Azure icons** and label every resource with its exact Azure service name.
- [ ] Draw explicit boundaries: **Azure Region, Availability Zones, Virtual Networks (VNets), Subnets, and Public vs. Private tiers**.
- [ ] Number the request flow (`1, 2, 3...`) so any reviewer can trace traffic end-to-end.
- [ ] Include a clear **legend**. An engineer unfamiliar with your team should understand the topology in under two minutes.
- [ ] Show **how** services integrate (protocols, private links, managed identities), not just disconnected boxes.

### What to Cover in Your Notes Sheet (1 Page)

- **Top 5 Architectural Decisions:** For each core Azure service you chose, explain *why* it fits NovaCorp's requirements and *which alternative* you rejected.
- **Threat Model & Security Posture:** Summarize what sensitive assets you are protecting, from which threats, and which controls enforce that protection.
- **HA, Scaling & FinOps:** Explain how the system stays available during failures and scales elastically for month-end load while keeping baseline costs low.
- **Monthly Cost Estimate:** Give a realistic ballpark monthly cost and highlight the design choices that keep spend under control.

## 4. Part B - Implementation (1.5 Hours)

Nobody expects a full ERP built in 90 minutes. Instead, build a **thin slice**: a small, live deployment that proves your key architectural decisions work in practice.

### Implementation Guidelines

- **Build on Stage 1:** Reuse your Docker containerization and CI/CD setup, deploying into the provided Azure starter pack (resource group, sample app, and deployment permissions).
- **Baseline Requirement:** A containerized application running live on **Microsoft Azure**, deployed automatically via a **CI/CD pipeline**.
- **Prove 2 Architectural Choices:** Pick two high-value elements from your locked diagram and make them real in Azure, for example:
  - Pulling secrets securely from **Azure Key Vault** via **Managed Identity**
  - Storing and serving files from private **Azure Blob Storage**
  - Streaming telemetry and error alerts into **Application Insights / Log Analytics**
  - Isolating a database behind private networking / firewall rules
- **Prioritize Architecture Over UI/Features:** A simple web page making one verified API call is plenty. Judges evaluate architectural rigor, not feature count.
- **Be Transparent:** Your diagram can represent the full target architecture while your deployment covers a subset. Just document the exact status honestly.

### Built Status Sheet (Final 20 Minutes)

Between **3:40 and 4:00**, list every component from your locked diagram and mark its true implementation state:

| Diagram Component | Status (`Built` / `Partly Built` / `Planned Only`) | Verification Notes |
| :--- | :--- | :--- |
| *Example: Container Registry & Compute* | Built | Image pushed via GitHub Actions; live endpoint responding |
| *Example: Key Vault + Managed Identity* | Partly Built | Vault provisioned; DB secret fetched at runtime |
| *Example: Multi-AZ Database Failover* | Planned Only | Documented in architecture & notes sheet |

> [!IMPORTANT]
> Judges will audit your live Azure resources against your locked diagram and Built Status Sheet. Marking a component as **Built** when it is not deployed or misconfigured will cost marks.

## 5. Judging Rubric

| Evaluation Area | Weight | What Judges Evaluate |
| :--- | :--- | :--- |
| **Architecture Design** | **80%** | Diagram clarity, completeness, network isolation, security posture, service trade-offs, resilience, and cost efficiency |
| **Live Implementation** | **12%** | Working Azure deployment, automated CI/CD pipeline, verified design proofs, and alignment with your diagram |
| **Presentation & Q&A** | **8%** | Clear 8-minute walkthrough and crisp, defensible answers during the 4-minute judge Q&A |
| **AI Bonus *(Optional)*** | **Up to +5%** | A practical, well-justified AI use case or working prototype that delivers clear business value |

*Note: In the event of a tie in total score, rankings are decided by the higher **Architecture Design (Part A)** score.*

> [!WARNING]
> **Diagram-to-Portal Consistency:** Judges will compare your locked diagram side-by-side with your live Azure Portal resources. Any contradiction (such as drawing a private database while leaving public network access enabled) will result in penalties. Every team member must be prepared to defend any component on the diagram.

## 6. Challenge Rules (Mandatory)

1. **Stay Within Boundaries:** Deploy strictly inside your assigned Azure Resource Group, permitted region, and budget cap.
2. **Zero Hardcoded Secrets:** Never commit passwords, connection strings, tokens, or keys to Git or bake them into container images.
3. **Hard Lock at 2:00:** Your architecture diagram freezes at the 2-hour mark. Modifying it afterward or submitting an altered version will be penalized.
4. **Honest Reporting:** Your diagram and **Built Status Sheet** must accurately reflect your actual Azure environment.
5. **No Public Data Exposure:** Never leave databases or private storage containers exposed to the public internet (`0.0.0.0/0`).
6. **Original Work Only:** Official Microsoft Learn documentation is allowed; copying pre-built third-party solutions is strictly prohibited.
7. **Shared Ownership:** Judges may direct technical questions to any member of your team.

> **Engineering Tip:** A clean, well-reasoned architecture that you can defend under pressure will always outscore an over-engineered diagram you cannot explain. Good luck!