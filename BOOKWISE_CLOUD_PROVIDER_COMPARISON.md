# BookWise — Phase 5A Cloud Provider Research & Selection

**Date:** 2026-12-15  
**Scope:** Research and provider selection only. No cloud accounts, billing, or resources were created, and no application/Docker files were modified.  
**Student Profile:** University student in Egypt seeking free/student-credit deployment, ideally **no payment card**, **zero unexpected charges**, public access, and a **genuine Linux VM with native Docker Compose** matching the academic assignment requirements.

---

## 1. Current Application Resource Requirements (Verified in Phase 4)

Based on [BOOKWISE_PHASE_4_DOCKER_REPORT.md](BOOKWISE_PHASE_4_DOCKER_REPORT.md), [BOOKWISE_ANTIGRAVITY_HANDOVER.md](BOOKWISE_ANTIGRAVITY_HANDOVER.md), and `Recommendation System & cloud Project.pdf`:

| Metric / Requirement | Measured / Verified Value | Deployment Implication |
|---|---|---|
| **Backend Peak Init RAM** | **1.527 GiB** (~1,564 MiB) | **512 MB and 1 GB RAM instances will OOM-kill** the backend. |
| **Backend Steady-State RAM** | **1.469 – 1.504 GiB** | Single Uvicorn worker holds fitted models in RAM. |
| **Frontend Steady-State RAM** | **17.57 – 18.35 MiB** | Nginx Alpine serving static Vite bundle. |
| **Combined Stack Peak RAM** | **~1.545 GiB** (init peak) / **~1.522 GiB** (steady) | Minimum viable: **2 GB RAM + 2 GB swap**; Preferred: **4 GB RAM**. |
| **CPU Usage** | **105.13% – 106.56%** during init (`OPENBLAS_NUM_THREADS=1`); **18.62%** under request burst; **0.15%** idle | Minimum **2 vCPU** (1 vCPU works slowly during init, 2–4 vCPU preferred). |
| **Docker Image Sizes** | **975 MB** (`bookwise-backend:12`) + **74.1 MB** (`bookwise-frontend:12`) = **~1.05 GB** | Plus OS, Docker Engine, BuildKit cache, and persistent SQLite volume. |
| **Storage Requirements** | **~129.5 MB** processed CSVs (`~231.6 MB` `data/` total) + `< 5 MB` SQLite | Minimum **15–20 GB SSD**; Preferred **25–30 GB SSD**. |
| **Readiness / Health Check** | `26.28 s` on 24-core WSL2 (`140.75 s` on Windows Python 3.13.5) | `start_period: 240s` already configured for slower 1–2 vCPU cloud VMs. |
| **Academic Assignment Fit** | *"Containerized using Docker and deployed on a Linux server, such as an Ubuntu virtual machine ... Dockerfiles and Docker Compose ... accessible through a web browser using the server IP address or hostname."* | Genuine Linux VM (Ubuntu 24.04 LTS, SSH, public IPv4, `docker compose up -d --build`) satisfies the rubric with **zero architectural changes**. |

---

## 2. Cloud Provider Comparison Table

| Provider | Infrastructure Type | Free / Student Credits | Egypt Available | Payment Card Required? | Suitable VM / Tier (≥ 2–4 GB RAM, 2 vCPU) | Native `docker-compose.yml` + SSH? | Unexpected Charge Risk | Assignment Fit |
|---|---|---|---|---|---|---|---|---|
| **Microsoft Azure for Students** | Genuine Linux VM (IaaS) | **$100 USD / 12 months** (renewable annually while student) + 12-mo free services | **Yes** | **No** (verified via university email or GitHub Student Pack) | `Standard_B2als_v2` / `B2s` / `B2ls_v2` (**2 vCPU, 4 GiB RAM**, Ubuntu 24.04 LTS) using $100 credit *(free 750-hr `B1s`/`B2ats_v2` are only 1 GiB RAM — too small)* | **Yes** (full Ubuntu VM, root SSH, public IPv4) | **None** (hard $0 spending limit; stops when credit ends unless manually upgraded) | **Excellent (Best Fit)** |
| **Oracle Cloud Free Tier** | Genuine Linux VM (IaaS) | **Always Free** (no credit expiration) | **Yes** (select nearby home region e.g. UAE/Frankfurt) | **Yes** (~$1 auth hold; **Egyptian debit/prepaid cards frequently declined**) | Always Free Ampere A1 (`VM.Standard.A1.Flex`): up to **2 OCPUs, 12 GB RAM**, 200 GB block storage *(updated from legacy 4 OCPU / 24 GB limit)* | **Yes** (Arm64 Ubuntu VM, SSH, public IPv4; Docker images build natively for `arm64`) | **Low** on Always Free; **Medium** if upgraded to PAYG to bypass capacity blocks | **Strong Alternative** (if card accepted & A1 capacity available) |
| **Google Cloud** | Genuine Linux VM (IaaS) | **$300 USD / 90-day** Free Trial + Always Free `e2-micro` | **Yes** | **Yes** (valid credit/supported debit card; ~$0–$1 hold) | `e2-medium` (**2 vCPU, 4 GB RAM**) via $300 90-day trial *(Always Free `e2-micro` is only **1 GB RAM** — insufficient)* | **Yes** (Ubuntu VM, SSH, external IP) | **None during trial** (suspends after 90 days unless manually upgraded) | **Good Fallback** (requires card; 90-day cap) |
| **AWS Free Tier** | Genuine Linux VM (IaaS) | **$100 sign-up credit** (+ up to $100 via tasks) for **up to 6 months** | **Yes** | **Yes** (mandatory international card; ~$1 hold) | `t3.small` (**2 vCPU, 2 GiB RAM** + 2 GB swap; Free Plan eligible) or `t3.medium` (**2 vCPU, 4 GiB RAM** using credits) | **Yes** (Ubuntu EC2, SSH, public IPv4) | **Low on Free Account Plan** (blocks non-free overages); **Medium on Paid Plan** | **Good Fallback** (requires card; 6-mo cap) |
| **DigitalOcean** | Genuine Linux VM (IaaS) | **$200 / 60-day** new-user promo *(Note: **no longer in GitHub Student Pack**)* | **Yes** | **Yes** (credit card or PayPal required) | Basic Droplet **4 GB RAM / 2 vCPU / 80 GB SSD** ($24/mo) or **2 GB / 1 vCPU** ($12–$14/mo) via 60-day trial | **Yes** (Ubuntu Droplet, SSH, public IPv4) | **Medium** (auto-bills card after 60 days or $200 depletion) | **Fallback** (requires card; short 60-day trial) |
| **Hetzner Cloud** | Genuine Linux VM (IaaS) | **None** (paid only; hourly with monthly cap) | **Yes** (EUR billing) | **Yes** (Visa/Mastercard/AMEX with EUR FX enabled) | **4 GB RAM / 2 vCPU** (CX/CPX series, **~€5–€6/mo** excl. VAT) | **Yes** (Ubuntu VM, SSH, public IPv4) | **Predictable/Low** (capped monthly, but paid from day 1) | **Low-cost Paid Fallback** (not free; EUR card FX limits in Egypt) |
| **Railway** | Managed PaaS (Containers) | **30-day Trial** + **$5/mo Free Plan** | **Yes** | **No** for Free/Trial; **Yes** for Hobby ($5/mo+) | Free plan capped at **0.5 GB RAM** (Trial **1 GB RAM**) and **sleeps after 5–10 min idle** -> **OOM-kills BookWise**; Hobby allows >2 GB but costs ~$20–$40+/mo usage-billed | **No** (no root Linux VM/SSH; converts Compose into separate billed services) | **Medium–High** on Hobby (usage-billed per GB-sec & vCPU-sec) | **Poor Fit** (free tier OOMs; not a Linux VM) |
| **Render** | Managed PaaS (Containers) | Free tier ($0) | **Yes** | **No** for Free; **Yes** for paid tiers | Free tier is **512 MB RAM** & sleeps after 15 min -> **OOM-kills BookWise**; **2 GB RAM / 1 vCPU (`1c-2g`) is $25/mo** | **No** (managed PaaS, no root SSH VM, no native `docker-compose.yml` web runtime) | **Low** on flat $25/mo, but expensive | **Poor Fit** (free tier OOMs; not a Linux VM) |

---

## 3. Verified Pricing and Eligibility Details

### A. Microsoft Azure for Students *(Recommended)*
- **Credits & Term:** **$100 USD** credit valid for **12 months** (renewable annually while enrolled full-time at an accredited degree-granting institution, age 18+).
- **Egypt Eligibility:** Available globally in 140+ countries/regions, **including Egypt**. Verified via institutional university email (e.g., `.edu.eg`) or via a verified **GitHub Student Developer Pack** plus phone verification.
- **VM Compute Pricing (2 vCPU / 4 GiB RAM — Preferred Tier for BookWise):**
  - `Standard_B2als_v2` (2 vCPU, 4 GiB RAM, AMD): **~$0.0376/hr (~$27.45/month** for 730 hrs in East US).
  - `Standard_B2s` / `Standard_B2ls_v2` (2 vCPU, 4 GiB RAM, Intel): **~$0.0416/hr (~$30.37/month** in US East; `B2s` **~$35.04/month** in West Europe).
  - *Why not the 750-hour free-tier SKUs (`B1s`, `B2ats_v2`, `B2pts_v2`)?* `B2ats_v2` has **1 GiB RAM** (and `B1s` has **1 GiB RAM**), which is below BookWise's measured `1.527 GiB` initialization peak. Using the $100 student credit on a **4 GiB RAM** (`B2als_v2` / `B2s` / `B2ls_v2`) VM gives ample headroom with zero swap pressure.
- **Supporting Costs (from $100 Credit):**
  - Managed SSD OS Disk (32–64 GB): **~$2.00–$5.00/month** (eligible 64 GB P6 SSD free-tier allowance may further offset storage costs depending on region/SKU).
  - Standard Public IPv4 Address: **~$3.60/month** (~$0.004/hr while allocated/attached).
- **Hard Spending Limit:** Built-in **$0 overage cap** — when the $100 credit expires or is spent, services automatically pause/disable with **no automatic charges**.

### B. Oracle Cloud Infrastructure (OCI) Free Tier *(Alternative)*
- **Always Free Compute (`VM.Standard.A1.Flex`, Arm64):** Current official OCI Always Free baseline provides **1,500 OCPU hours** and **9,000 GB hours** per month — equivalent to **2 OCPUs and 12 GB RAM running 24/7** (updated downward from Oracle's older 4 OCPU / 24 GB RAM allowance), plus up to **200 GB Always Free Block Volume** storage and a public IPv4 address.
- **Compatibility with BookWise:** `python:3.11-slim`, `node:22-alpine`, `nginx:1.27-alpine`, `pandas`, and `numpy` all publish `linux/arm64` artifacts, so `docker compose up -d --build` on an Arm64 Ubuntu VM builds native Arm64 containers without code changes.
- **Limitation:** Always Free Ampere A1 shapes frequently hit **"Out of host capacity"** in popular regions unless you retry across Availability Domains or upgrade to Pay-As-You-Go (PAYG).

### C. Google Cloud, AWS, DigitalOcean, Hetzner, Railway & Render
- **Google Cloud:** **$300 / 90-day Free Trial** available in Egypt; requires credit/supported debit card; `e2-medium` (2 vCPU, 4 GB RAM) costs ~$24–$30+/month against the $300 trial credit (suspends at 90 days unless manually upgraded). Always Free `e2-micro` (1 GB RAM) is too small.
- **AWS:** **$100 sign-up credit** (+ up to $100 via console learning activities) valid for **up to 6 months** under the **Free Account Plan** (automatically blocks out-of-pocket overages). `t3.small` (2 vCPU, 2 GiB RAM, ~$15/mo) is Free Plan eligible (needs 2 GB swap); `t3.medium` (2 vCPU, 4 GiB RAM, ~$30/mo) uses credits. Requires a valid international bank card in Egypt.
- **DigitalOcean:** **Removed from GitHub Student Developer Pack.** Standard new-account promo offers **$200 for 60 days** ($24/mo for 4 GB / 2 vCPU Droplet), requiring a card or PayPal.
- **Hetzner Cloud:** No free tier (~€5–€6/mo excl. VAT for 4 GB RAM / 2 vCPU), requires EUR-capable international card.
- **Railway & Render:** Neither provides a raw Ubuntu Linux VM with SSH and native `docker compose`, and both free tiers (**0.5 GB RAM** on Railway Free / **1 GB** on Railway Trial; **512 MB RAM** on Render Free) will OOM-kill BookWise's **1.527 GiB** backend.

---

## 4. Payment Card Requirements (Egypt Context)

| Provider | Card Required? | Egypt Student Practicality |
|---|---|---|
| **Microsoft Azure for Students** | **No** | **Highest.** No card needed at all; immune to Egyptian debit/prepaid FX restrictions. |
| **Oracle Cloud Free Tier** | **Yes** (~$1 auth hold) | **Medium–Low.** Egyptian prepaid/virtual cards and many local debit cards are commonly declined by Oracle's fraud checks; requires a physical bank credit/international debit card with matching billing address. |
| **Google Cloud / AWS / DigitalOcean / Hetzner** | **Yes** | **Medium.** Requires Visa/Mastercard enabled for online international USD/EUR transactions (often restricted on standard Egyptian EGP debit cards; requires a credit card or FX-enabled card). |
| **Railway / Render** | **No** for unusable 512 MB free tier; **Yes** for ≥2 GB paid tier | **Poor** for this project (free tiers OOM; paid tiers require international card). |

---

## 5. Official Source Links

- **Microsoft Azure for Students:** [https://azure.microsoft.com/en-us/free/students/](https://azure.microsoft.com/en-us/free/students/)
- **Microsoft Azure Education Program FAQ:** [https://learn.microsoft.com/en-us/azure/education-hub/azure-dev-tools-teaching/program-faq](https://learn.microsoft.com/en-us/azure/education-hub/azure-dev-tools-teaching/program-faq)
- **GitHub Student Developer Pack:** [https://education.github.com/pack](https://education.github.com/pack)
- **Oracle Cloud Free Tier:** [https://www.oracle.com/cloud/free/](https://www.oracle.com/cloud/free/)
- **Oracle Cloud Always Free Resources Docs:** [https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- **Google Cloud Free Program:** [https://cloud.google.com/free](https://cloud.google.com/free)
- **AWS Free Tier:** [https://aws.amazon.com/free](https://aws.amazon.com/free)
- **Railway Pricing:** [https://railway.com/pricing](https://railway.com/pricing)
- **Render Pricing:** [https://render.com/pricing](https://render.com/pricing)
- **DigitalOcean Droplets Pricing:** [https://www.digitalocean.com/pricing/droplets](https://www.digitalocean.com/pricing/droplets)
- **Hetzner Cloud:** [https://www.hetzner.com/cloud](https://www.hetzner.com/cloud)

---

## 6. Recommended Provider

### 🏆 Primary Recommendation: **Microsoft Azure for Students** (`Ubuntu 24.04 LTS` Linux VM)

- **Recommended VM Size:** `Standard_B2als_v2` (AMD, 2 vCPU, **4 GiB RAM**) — or `Standard_B2s` / `Standard_B2ls_v2` (Intel, 2 vCPU, **4 GiB RAM**) depending on which SKU has regional quota/capacity in your allowed student regions — paired with a **30–64 GB Managed SSD** and **2 GB swap file** as extra safety margin.
- **Why It Wins for You:**
  1. **Zero payment card required** and **zero risk of unexpected bills** (hard $100 credit cap, auto-stops rather than charging).
  2. **Officially available in Egypt** via university email or GitHub Student Developer Pack.
  3. **Satisfies every academic requirement verbatim:** genuine Ubuntu Linux VM, full SSH access, public IPv4 address, native Docker Engine & Docker Compose running the exact Phase 4 stack unchanged (`http://<PUBLIC_IP>:8080` or `:80`).
  4. **Preferred 4 GiB RAM spec:** Comfortably handles BookWise's `1.527 GiB` initialization peak plus OS/Docker overhead with ~2.3+ GiB spare memory.

---

## 7. Alternative Provider

### 🥈 Alternative Recommendation: **Oracle Cloud Free Tier** (`VM.Standard.A1.Flex`, Ubuntu 24.04 LTS Arm64)

- **When to Choose This Instead:** If Azure for Students verification fails for your university domain/GitHub Pack **or** you want a server that stays **free permanently beyond 12 months** AND you have an **Egyptian bank credit card** (physical Visa/Mastercard with international online spend enabled).
- **Recommended VM Shape:** Always Free Ampere A1 (`VM.Standard.A1.Flex`, **2 OCPUs, 8–12 GB RAM**, **50 GB Boot Volume**) in a nearby commercial region (e.g., UAE East / Frankfurt).
- **Secondary Card-Backed Fallbacks:** **AWS Free Account Plan** (`t3.medium` 4 GiB or `t3.small` 2 GiB + 2 GB swap using $100–$200 credits, 6-month limit) or **Google Cloud Free Trial** (`e2-medium` 4 GiB using $300 credits, 90-day limit).

---

## 8. Expected Deployment Cost

| Scenario (Azure for Students — `Standard_B2als_v2` or `B2s` / `B2ls_v2`, 2 vCPU, 4 GiB RAM, 32–64 GB SSD, Public IP) | Monthly Rate Against $100 Credit | Out-of-Pocket Cash Cost |
|---|---|---|
| **Running 24/7 continuously** | **~$33 – $44 / month** (compute ~$27.45–$35.04 + disk ~$2–$5 + public IP ~$3.60) | **$0.00** (covered for **~2.2–3.0 months** by the $100 student credit) |
| **Demo-efficient (deallocated when idle between testing & defense)** | **~$6 – $12 / month** (disk + static IP while stopped, compute only during active dev/demo hours) | **$0.00** (lasts **8–12 months** on the $100 credit) |
| **Oracle Cloud Always Free Alternative (2 OCPUs, 12 GB RAM, ≤200 GB disk)** | **$0.00 / month** | **$0.00** (subject to ~$1 temporary card verification hold) |

---

## 9. Expected Deployment Limitations

1. **Azure Regional / SKU Policy (`Allowed resource deployment regions`):** Student subscriptions restrict which Azure regions and VM SKUs are available. You may need to check **Azure Policy -> Assignments -> Allowed resource deployment regions** and pick an allowed region that has `B2als_v2`, `B2s`, or `B2ls_v2` capacity (e.g., `eastus`, `eastus2`, `westeurope`, `francecentral`, `uaenorth`).
2. **12-Month Credit Expiration:** Azure for Students credits expire after 12 months (renewable if still a student) and stop running once $100 is exhausted.
3. **Cold-Start Time on 2 vCPU Cloud VM:** While WSL2 (24 host CPUs) booted in `26.28 s`, a shared/burstable 2 vCPU cloud VM will take an estimated **~40–120 seconds** to fit models on startup; `Dockerfile` and `docker-compose.yml` already use `start_period: 240s` to accommodate this cleanly.
4. **Academic HTTP Scope:** By default, the stack exposes HTTP on port `8080` (or `80` if mapped in `.env` / Azure NSG). HTTPS/TLS with a custom domain is optional per the assignment (*"accessible through a web browser using the server IP address or hostname"*).
5. **Oracle Cloud Backup Hurdles (if used as fallback):** Card verification rejections in Egypt and `"Out of host capacity"` errors on Always Free Arm64 shapes.

---

## 10. Exact Account Setup Steps Required From You (Before Phase 5B Deployment)

To proceed with **Microsoft Azure for Students** without entering a credit card:

1. **Confirm University Verification Option:**
   - **Option A (Direct University Email):** Check that you can log in to your Egyptian university email (`@*.edu.eg` or institutional domain).
   - **Option B (GitHub Student Developer Pack — Recommended if university email isn't auto-recognized):**
     1. Visit [https://education.github.com/pack](https://education.github.com/pack) and sign in with your GitHub account.
     2. Add your university email and upload proof of enrollment (e.g., dated student ID / enrollment certificate) if requested, then wait for approval.
2. **Activate Azure for Students:**
   1. Open [https://azure.microsoft.com/en-us/free/students/](https://azure.microsoft.com/en-us/free/students/) in an Incognito/Private browser window and click **Start free**.
   2. Sign in with your **personal Microsoft account** (or create one) — do **not** enter any credit card.
   3. Complete **Academic Verification** (via your university email or **"Sign in with GitHub"** using your approved GitHub Student Developer Pack) and **SMS/Phone verification**.
   4. Accept the subscription agreement and confirm you see an active **Azure for Students** subscription with **$100.00 credit** in the Azure Portal (`https://portal.azure.com` -> **Cost Management + Billing**).
3. **Check Allowed Regions (Quick 1-Minute Check in Azure Portal):**
   - In Azure Portal search **Policy** -> **Assignments** -> open **Allowed resource deployment regions** (if present) and note the allowed regions list (e.g., `East US`, `West Europe`, `France Central`, `UAE North`).
4. **Confirm Back to Me Before Phase 5B:**
   - Tell me which provider/account is activated (Azure for Students, or Oracle Cloud if you chose the alternative), and whether you would like step-by-step instructions (or SSH/CLI guidance) to provision the Ubuntu 24.04 LTS VM (`Standard_B2als_v2` / `B2s` / `B2ls_v2`, 2 vCPU, 4 GiB RAM) and deploy BookWise with `docker compose up -d --build`.

*Stopping here per Phase 5A scope. Waiting for your confirmation and approval before proceeding to actual cloud deployment (Phase 5B).*
