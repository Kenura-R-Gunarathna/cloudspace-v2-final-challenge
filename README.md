# NovaCorp ERP - Azure Architecture Challenge (Final Stage)

Welcome to the Final Stage: Azure Architecture Challenge at CloudSpace v2.0 Grand Finale. Read through this guide before you start so you know the exact schedule, repository rules, deliverables, and judging criteria.

**How this challenge works:** We are not giving you a step-by-step tutorial. The prompts in this guide point you toward the right architectural questions. Deciding what to design, why it fits, and how to defend your trade-offs is your job as an engineer.

## 1. The Scenario

**NovaCorp** is a manufacturing enterprise with roughly **2,000 employees** operating across multiple sites. The company is migrating to a cloud-native **Enterprise Resource Planning (ERP)** platform covering core modules including **Identity, Inventory, Sales, Master Data, Reporting, Procurement, and Finance**.

Leadership has laid out four clear constraints:

**Strict Data Protection:** Employee PII, authentication tokens, and financial ledgers are highly sensitive. Any unauthorized access or data leak is a critical business risk.

**Spiky Traffic & Tight Budget:** System load surges heavily during month-end closing and stays low the rest of the month. Your infrastructure budget is limited.

**High Availability (HA):** Floor staff and back-office teams depend on the ERP all day. Unplanned downtime directly halts operations.

**Practical AI (Optional):** Management is open to AI capabilities, but only if they solve a real operational bottleneck rather than adding complexity for its own sake.

**Your Objective:** Architect the complete production solution on **Microsoft Azure**, then validate your design by deploying a **working thin slice** into your live Azure environment.

## 2. Official Challenge Schedule

| Time | Phase | What Your Team Does |
| :--- | :--- | :--- |
| **11:00 AM - 01:00 PM** | **Part A: Architecture Phase** | Design your solution, push your diagram and notes sheet into the `architecture/` folder in your Team Leader's public GitHub repository, and submit your repository link before **01:00 PM**. |
| **01:00 PM (Sharp)** | **Architecture Hard Lock** | Submit your Team Name and GitHub Repository URL via the [01:00 PM Architecture Lock & Repo Submission Form](https://forms.cloud.microsoft/r/ZkkKwPd75i). Any changes pushed to `architecture/` after **01:00 PM** are excluded from grading. |
| **01:30 PM - 02:00 PM** | **Lunch Break** | Judges review locked architecture submissions during the break and build window. |
| **02:00 PM - 03:30 PM** | **Part B: Implementation Phase** | Deploy a working thin slice on Azure (CI/CD pipeline and two verified architectural proofs) in the **exact same repository** and update the Built Status Table before **03:30 PM**. |
| **03:30 PM - 04:30 PM** | **Judging & Evaluation** | Team-by-team evaluation with the Judging Panel (architecture walkthrough and technical Q&A). |

## 3. Repository Setup & Single-Repository Rule

No team can push directly to the official challenge repository because it remains read-only for participants so everyone's starting files stay safe. When your team forks the official challenge repository, all commits and pushes go into your own forked repository under your Team Leader's GitHub account, never into the main challenge repository.

### Step-by-Step Git Workflow for Your Team

1. **Fork the Official Repository (Set Visibility to Public):**
   Click **Fork** on the official challenge repository to create a copy under your **Team Leader's GitHub account**. Make sure the repository visibility is set to **Public** so the organizers can snapshot your `architecture/` folder at the **01:00 PM** lock and judges can review your code during evaluation. *(Note: Because this is a public repository, never commit any passwords, API keys, JWT secrets, or Azure credentials.)*

2. **Invite Teammates as Collaborators:**
   In the Team Leader's repository, open **Settings > Collaborators** and invite your teammates so everyone can push work safely to your team's repository.

3. **Clone Your Team's Repository:**
   Have every teammate clone your Team Leader's forked repository URL (not the main challenge repository URL):

   ```bash
   git clone <TEAM_LEADER_GITHUB_REPO_URL>
   cd <your-repo-folder>
   ```

4. **Single-Repository Continuity Rule:**
   You must use the **exact same GitHub repository URL** you submit at `01:00 PM` for **Part B (`02:00 PM - 03:30 PM`)** as well. Do not switch to a different repository during the implementation phase.

5. **Keep This Exact Folder Structure:**

   ```text
   your-team-repo/
   ├── architecture/
   │   ├── architecture-diagram.png   # Required (.png, .pdf, or .drawio) - locked at 01:00 PM
   │   └── architecture-notes.pdf     # Required (.pdf or .md) - up to 3 pages + diagram screenshot
   ├── .github/workflows/             # Automated CI/CD workflow files (Part B)
   ├── frontend/                      # Existing React frontend application
   ├── services/                      # Existing Spring Boot microservices & API Gateway
   └── README.md                      # Update the Built Status Table before 03:30 PM
   ```

## 4. Part A - Architecture Phase (11:00 AM - 01:00 PM)

### How to Submit Before 01:00 PM Sharp

Complete both steps before **01:00 PM**:

1. **Push Both Required Files into `architecture/`:** In the root directory of your Team Leader's GitHub repository, create an `architecture/` folder and push:
   * `architecture/architecture-diagram.png` (or `.pdf` / `.drawio`): A clear, readable 1-page diagram of your complete Azure architecture covering the frontend, API gateway, domain microservices, databases, caching, and event streaming.
   * `architecture/architecture-notes.pdf` (or `.md`): A concise notes sheet (**up to 3 pages**) explaining your key architectural decisions, security posture, scaling/HA/FinOps, and monthly cost estimate, including a clear screenshot of your diagram (plus an optional read-only diagram link).

2. **Submit via the 01:00 PM Form:** Before **01:00 PM sharp**, the Team Leader must submit their Team Name and GitHub Repository URL using the link below:

   [**Submit Team Name & GitHub Repo Before 01:00 PM**](https://forms.cloud.microsoft/r/ZkkKwPd75i)

**Important:** At **01:00 PM sharp**, the technical team snapshots and locks the `architecture/` folder across all submitted repositories. Do not edit or push changes to `architecture/` after **01:00 PM**. Any late changes will not count toward your score and may result in penalties.

### Architecture Prompts for Your Diagram

Walk through the lifecycle of a single user request, from the browser through the API Gateway and domain microservices to the data and messaging tiers and back, and make sure your diagram answers these engineering questions:

**Ingress & Edge Security:** How do users enter the platform? What sits between the public internet and your compute tier, and how do you mitigate common web exploits (such as WAF, DDoS protection, and TLS termination)?

**Network Segmentation:** Which endpoints must be public-facing, and which resources must stay completely isolated? How do you structure your VNets, subnets, NSGs, and private endpoints so internal services, databases, cache, and message brokers never traverse the public internet?

**Identity & Access Management (IAM):** How do end users authenticate (such as Entra ID, SSO, and RBAC)? How do backend microservices authenticate with databases, secrets, and storage without hardcoding credentials (such as Managed Identities)?

**Secrets & Encryption:** Where do database passwords, JWT signing keys, certificates, and API keys live (such as Azure Key Vault)? How is data encrypted both at rest and in transit?

**Compute Platform:** Where do your containers run, and why is that service (such as Azure Container Apps, AKS, or App Service) the right trade-off for this microservices workload and budget?

**Data, Cache & Event Streaming:** How do you separate transactional ERP data (relational databases per service), distributed caching/rate limiting (Redis), event-driven messaging (Kafka / Azure Event Hubs), and unstructured files such as PDF invoices and reports (object storage)?

**Observability:** How will you track latency, throughput, distributed traces, and errors across microservices in real time and alert on-call engineers before users notice degradation?

**CI/CD & Container Registry:** How does code move safely from a developer's laptop to production? Where are container images built, scanned, and stored?

**Resilience & Disaster Recovery (DR):** How does the system survive a single instance crash, an Availability Zone (AZ) outage, or accidental data deletion (backups, point-in-time restore, RPO/RTO)?

**Elastic Scaling & FinOps:** How does your architecture autoscale to absorb month-end closing spikes without paying for idle peak capacity all month?

**AI Integration (Optional):** Is there a clear, high-ROI ERP workflow where AI adds real value? If not, leave it out.

### Diagram Quality Standards

* [ ] Use **official Azure icons** and label every resource with its exact Azure service name.
* [ ] Draw explicit boundaries: **Azure Region, Availability Zones, Virtual Networks (VNets), Subnets, and Public vs. Private tiers**.
* [ ] Number the request flow (`1, 2, 3...`) so any reviewer can trace traffic end-to-end.
* [ ] Include a clear **legend**. An engineer unfamiliar with your team should understand the topology in under two minutes.
* [ ] Show **how** services integrate (protocols, private links, managed identities), not just disconnected boxes.

### What to Cover in Your Notes Sheet (Up to 3 Pages)

**Top 5 Architectural Decisions:** For each core Azure service you chose, explain why it fits NovaCorp's requirements and which alternative you rejected.

**Threat Model & Security Posture:** Summarize what sensitive assets you are protecting, from which threats, and which controls enforce that protection.

**HA, Scaling & FinOps:** Explain how the system stays available during failures and scales elastically for month-end load while keeping baseline costs low.

**Monthly Cost Estimate:** Give a realistic ballpark monthly cost and highlight the design choices that keep spend under control.

## 5. Part B - Implementation Phase (02:00 PM - 03:30 PM)

Nobody expects all 11 containers in `docker-compose.yml` deployed in 90 minutes. Instead, build a **thin slice**: a small, live deployment in your Azure subscription that proves your key architectural decisions from your locked diagram work in practice.

### Implementation Guidelines

**Reuse Stage 1 & Starter Pack:** Build on your Stage 1 Docker containerization and CI/CD setup, deploying into your provided **Azure Starter Pack** (assigned Resource Group, permitted region, and deployment permissions) inside the **exact same GitHub repository submitted at 01:00 PM**.

**Baseline Requirement:** Deploy a live containerized slice of the application on **Microsoft Azure** (for example, `frontend` + `api-gateway` + `identity-service` or `inventory-service` backed by a managed database) via an automated **CI/CD pipeline** (such as GitHub Actions) using GitHub Secrets. Remove or replace any hardcoded secrets from the starter configuration, and never commit passwords, JWT keys, or connection strings in code or workflows.

**Prove 2 Architectural Choices:** Pick two high-value elements from your locked diagram and demonstrate them working in Azure (2 architectural proofs), for example:

* Pulling secrets securely from **Azure Key Vault** via **Managed Identity**
* Storing and serving files from private **Azure Blob Storage**
* Streaming telemetry and error alerts into **Application Insights / Log Analytics**
* Isolating a database behind private networking / firewall rules

**Prioritize Architecture Over UI/Features:** A working frontend or API endpoint making one verified backend call is plenty. Judges evaluate architectural rigor, not feature count.

**Be Transparent:** Your diagram represents the full target production architecture while your deployment covers a subset. Clearly record what is `Built`, `Partly Built`, or `Planned Only` in the Built Status Table below before **03:30 PM**.

### Built Status Table (Update Before 03:30 PM)

Before judging starts at **03:30 PM**, replace the example rows below with the actual components from your locked diagram, fill in your live URLs, and push the updated `README.md` to your `main` branch so judges can check your live environment against your locked architecture:

**Live Azure App URL:** `<INSERT_YOUR_LIVE_AZURE_APP_URL>`

**Azure Resource Group:** `<INSERT_YOUR_ASSIGNED_RESOURCE_GROUP>`

| Diagram Component | Status (`Built` / `Partly Built` / `Planned Only`) | Verification Notes |
| :--- | :--- | :--- |
| *Example: Container Registry & Compute* | Built | Image pushed via GitHub Actions; live endpoint responding |
| *Example: Key Vault + Managed Identity* | Partly Built | Vault provisioned; DB/JWT secret fetched at runtime |
| *Example: Multi-AZ Database & Event Streaming* | Planned Only | Documented in architecture & notes sheet |

**Important:** Judges will review your locked `architecture/` files and verify your live Azure Portal resources and GitHub repository during Q&A. Claiming a component is `Built` when it is not deployed or misconfigured will result in point deductions.

## 6. Judging Rubric

| Evaluation Area | Weight | What Judges Evaluate |
| :--- | :--- | :--- |
| **Architecture Design** | **80%** | Diagram clarity, completeness, network isolation, security posture, service trade-offs, resilience, and cost efficiency |
| **Live Implementation** | **12%** | Working Azure deployment, automated CI/CD pipeline, verified design proofs, and alignment with your diagram |
| **Presentation & Q&A** | **8%** | Clear architecture walkthrough and crisp, defensible answers during panel Q&A |
| **AI Bonus *(Optional)*** | **Up to +5%** | A practical, well-justified AI use case or working prototype that delivers clear business value |

*Note: In the event of a tie in total score, rankings are decided by the higher Architecture Design (Part A) score.*

**Warning (Diagram-to-Portal Consistency):** Judges will compare your locked architecture diagram side-by-side with your live Azure Portal resources. Any contradiction (such as drawing a private database while leaving public network access enabled) will result in penalties. Every team member must be prepared to defend any component on the diagram.

## 7. Challenge Rules (Mandatory)

1. **Stay Within Boundaries:** Deploy strictly inside your assigned Azure Resource Group, permitted region, and budget cap.
2. **Zero Hardcoded Secrets:** Never commit passwords, connection strings, JWT secrets, tokens, or keys to Git or bake them into container images.
3. **Hard Lock at 01:00 PM:** Your `architecture/` folder freezes at **01:00 PM**. Modifying or pushing altered architecture files afterward will be penalized.
4. **Honest Reporting:** Your locked architecture files and Built Status Table must accurately reflect your actual Azure environment.
5. **No Public Data Exposure:** Never leave databases or private storage containers exposed to the public internet (`0.0.0.0/0`).
6. **Original Work Only:** Official Microsoft Learn documentation is allowed; copying pre-built third-party solutions is strictly prohibited.
7. **Shared Ownership:** Judges may direct technical questions to any member of your team during evaluation.

**Engineering Tip:** A clean, well-reasoned architecture that you can defend under pressure will always outscore an over-engineered diagram you cannot explain. Good luck!