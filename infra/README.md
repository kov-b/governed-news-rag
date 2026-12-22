# Infrastructure Guide (`gdelt-intel-rag` v1.0)

This directory provisions a reproducible, scale-to-zero Google Cloud deployment for `gdelt-intel-rag` with keyless GitHub Actions CI/CD, least-privilege resource IAM, internal-only MCP networking, Secret Manager secret references, scheduled GDELT ingestion, billing budgets, and Cloud Monitoring SLO alerts.

> **Important FinOps & Safety Note:** Nothing under `infra/terraform/` has been applied automatically. `bootstrap/` creates a versioned GCS bucket for remote state; the root module supports both a **near-zero-cost external tier** (`db_provider = "external"`, `cache_provider = "external"`) and **optional managed Cloud SQL / Memorystore** (cost warnings below).

---

## 1. Architecture Overview

```text
Internet ──► Cloud Run (api, min=0, max=3, 2 CPU / 4Gi, ingress=ALL)
                │  1. Validates client ES256 JWT + RLS context
                │  2. Fetches Google OIDC ID token (metadata server)
                │  3. Exchanges scoped MCP JWT
                ▼
         [Direct VPC Egress]
                │
                ▼
         Cloud Run (mcp, min=0, max=3, 1 CPU / 2Gi, ingress=INTERNAL_ONLY)
                │  IAM roles/run.invoker granted ONLY to api-sa
                ▼
   External PG+pgvector (Neon/Supabase)  OR  Cloud SQL Postgres 16 (private IP + SSL)
   External Redis (Upstash)              OR  Memorystore Redis 7.2 (private IP + TLS/AUTH)

Cloud Scheduler (*/15 * * * *) ──OIDC──► Cloud Run Job (ingest)
One-off migrations               ──────► Cloud Run Job (migrate)
GitHub Actions (deploy.yml)      ──WIF─► deployer-sa ──► Artifact Registry + Cloud Run
```

---

## 2. Service Accounts & Least-Privilege IAM

| Service Account | Purpose | Granted Permissions (Resource-Scoped) |
|---|---|---|
| `gdelt-intel-api-sa` | Public API & LangGraph agent | `roles/secretmanager.secretAccessor` on reader, writer, checkpoint DB URLs, Redis URL, Gemini key, JWT private key & JWKS; `roles/run.invoker` on `mcp` service only |
| `gdelt-intel-mcp-sa` | Stateless MCP server | `roles/secretmanager.secretAccessor` on reader, writer DB URLs, Redis URL, JWT JWKS |
| `gdelt-intel-ingest-sa` | Scheduled `ingest` & one-off `migrate` jobs | `roles/secretmanager.secretAccessor` on reader, writer, owner, maint DB URLs, Redis URL; `roles/run.invoker` on `ingest` job; optional `roles/bigquery.dataEditor` on `gdelt_intel` dataset |
| `gdelt-intel-deployer-sa` | Keyless GitHub Actions deploy | `roles/iam.workloadIdentityUser` restricted to `assertion.repository == var.github_repository`; `roles/artifactregistry.writer` on app repo; `roles/run.developer` on `api`, `mcp`, `ingest`, `migrate` only |

No `roles/owner`, `roles/editor`, or JSON service account keys are created anywhere.

---

## 3. Input Variables (`infra/terraform/variables.tf`)

| Variable | Default | Notes |
|---|---|---|
| `project_id` | _(required)_ | GCP project ID |
| `region` | `us-central1` | Deployment & Artifact Registry region |
| `github_repository` | `<owner>/<repo>` | Repo allowed to assume `deployer-sa` via WIF |
| `image_uri` | _(required)_ | Built image URI (`...@sha256:...` recommended) |
| `db_provider` | `"external"` | `"external"` (Neon/Supabase free tier) or `"cloudsql"` (billed hourly!) |
| `cache_provider` | `"external"` | `"none"`, `"external"` (Upstash free tier), or `"memorystore"` (billed hourly!) |
| `enable_bigquery` | `false` | Creates partitioned/clustered `gdelt_intel.events` table (`30d` expiration) |
| `enable_direct_vpc_egress` | `true` | Routes `api -> mcp` and VPC resources over Direct VPC egress |
| `monthly_budget_usd` | `15` | Budget cap with `50%`, `90%`, `100%` alerts when `billing_account_id` is set |

---

## 4. Exact Human Provisioning, Secret Setup & Apply Order

Run these commands locally (never paste live secret values into git or `.tf` files):

```bash
# 1. Authenticate & target your GCP project
gcloud auth login
gcloud auth application-default login
export PROJECT_ID="your-gcp-project-id"
export STATE_BUCKET="${PROJECT_ID}-tfstate"
gcloud config set project "${PROJECT_ID}"

# 2. Bootstrap state bucket & enable APIs (one time)
cd infra/terraform/bootstrap
terraform init
terraform apply \
  -var="project_id=${PROJECT_ID}" \
  -var="state_bucket_name=${STATE_BUCKET}"

# 3. Initialize root module against GCS remote state
cd ..
cp backend.hcl.example backend.hcl   # edit bucket = "${STATE_BUCKET}"
cp terraform.tfvars.example terraform.tfvars  # set project_id, image_uri, billing_account_id
terraform init -backend-config=backend.hcl

# 4. Build & push initial image before first Cloud Run apply
cd ../..
gcloud auth configure-docker us-central1-docker.pkg.dev
docker build -t "us-central1-docker.pkg.dev/${PROJECT_ID}/gdelt-intel-repo/gdelt-intel-rag:v1.0.0" .
docker push "us-central1-docker.pkg.dev/${PROJECT_ID}/gdelt-intel-repo/gdelt-intel-rag:v1.0.0"

# 5. Create secrets & infra shell, then populate Secret Manager versions out-of-band
cd infra/terraform
terraform plan -out=tfplan
terraform apply tfplan

# Populate each Secret Manager container (replace placeholders with real values)
printf '%s' "${DATABASE_URL}"            | gcloud secrets versions add gdelt-intel-database-url-reader --data-file=-
printf '%s' "${DATABASE_URL_WRITER}"     | gcloud secrets versions add gdelt-intel-database-url-writer --data-file=-
printf '%s' "${DATABASE_URL_OWNER}"      | gcloud secrets versions add gdelt-intel-database-url-owner --data-file=-
printf '%s' "${CHECKPOINT_DATABASE_URL}" | gcloud secrets versions add gdelt-intel-database-url-checkpoint --data-file=-
printf '%s' "${DATABASE_URL_AUDITOR}"    | gcloud secrets versions add gdelt-intel-database-url-auditor --data-file=-
printf '%s' "${DATABASE_URL_MAINT}"      | gcloud secrets versions add gdelt-intel-database-url-maint --data-file=-
printf '%s' "${REDIS_URL}"               | gcloud secrets versions add gdelt-intel-redis-url --data-file=-
printf '%s' "${GEMINI_API_KEY}"          | gcloud secrets versions add gdelt-intel-gemini-api-key --data-file=-
gcloud secrets versions add gdelt-intel-jwt-private-key --data-file=../../.secrets/signing_key.pem
gcloud secrets versions add gdelt-intel-jwt-jwks --data-file=../../.secrets/jwks.json

# 6. Run initial schema migrations and bootstrap GDELT ingestion once
gcloud run jobs execute gdelt-intel-migrate --region=us-central1 --wait
gcloud run jobs execute gdelt-intel-ingest  --region=us-central1 --wait
```

Configure GitHub repository secrets/variables for `.github/workflows/deploy.yml`:
- `WIF_PROVIDER`: output `workload_identity_provider`
- `WIF_SERVICE_ACCOUNT`: output `deployer_service_account`
- `GCP_PROJECT_ID`, `GCP_REGION`, `ARTIFACT_REGISTRY_REPO`

---

## 5. Monthly FinOps Cost Estimate (Low-Traffic Portfolio / Demo Usage)

| Configuration | Component Breakdown | Estimated Monthly Cost (USD) | Warning |
|---|---|---:|---|
| **Default Free/External Tier** (`db_provider="external"`, `cache_provider="external"`) | Cloud Run `api` + `mcp` (`min_instances=0`, within GCP 2M req free tier), Cloud Scheduler (first 3 jobs free), Neon/Supabase free Postgres+pgvector, Upstash free Redis, Artifact Registry (< 5 GB ~$0.20) | **~$0.20 – $1.00 / mo** + Gemini token spend | Recommended for portfolio & CI verification |
| **Managed Postgres** (`db_provider="cloudsql"`) | Adds `db-f1-micro` Cloud SQL Postgres + 10 GB SSD + PITR + Private Service Access | **+$9.00 – $15.00 / mo** | **Destroy when idle** (`deletion_protection=true` must be turned off before `destroy`) |
| **Managed Redis** (`cache_provider="memorystore"`) | Adds Basic 1 GB Memorystore Redis 7.2 instance | **+$35.00 / mo** | **Avoid** unless production SLA requires managed in-VPC Redis |

---

## 6. Teardown Order (Prevent Residual Charges)

```bash
cd infra/terraform
# If db_provider="cloudsql" was enabled, temporarily set deletion_protection=false and apply first
terraform destroy
cd bootstrap
terraform destroy   # Delete GCS state bucket only if project teardown is permanent
```

---

## 7. 1-to-1 AWS Parity Map (`§S10`)

| Layer | Implemented (GCP / Open Source) | AWS Equivalent (Documented Parity) |
|---|---|---|
| API & MCP Runtime | Cloud Run v2 (`api` public + `mcp` internal-only, `min=0`) | ECS Fargate / AWS App Runner (private VPC ALB or Service Connect for MCP) |
| Scheduled Ingestion | Cloud Run Job (`ingest`) + Cloud Scheduler (`*/15 * * * *`) | EventBridge Scheduler + ECS Fargate Task |
| Vector + RBAC Database | External PostgreSQL + pgvector (Neon) or Cloud SQL Postgres 16 | Amazon Aurora PostgreSQL (`pgvector`) or RDS PostgreSQL |
| Semantic Cache / RL | External Redis (Upstash) or Memorystore Redis 7.2 (TLS + AUTH) | Amazon ElastiCache Serverless (Valkey / Redis) |
| Analytics Warehouse | BigQuery `gdelt_intel.events` (day partitioned + clustered) | Amazon Athena over S3 Parquet / AWS Glue Catalog |
| Container Registry | Artifact Registry (Docker + keep-10 cleanup policy) | Amazon ECR (with lifecycle policy) |
| Secrets & Keyless CI/CD | Secret Manager + Workload Identity Federation (`deployer-sa`) | AWS Secrets Manager + GitHub OIDC IAM Role (`sts:AssumeRoleWithWebIdentity`) |
| Telemetry & Budget Alerts | OpenTelemetry -> Cloud Trace / Monitoring + `google_billing_budget` | AWS Distro for OpenTelemetry (ADOT) -> X-Ray / CloudWatch + AWS Budgets |
| IaC | Terraform (`hashicorp/google ~> 6.0`) | Terraform (`hashicorp/aws ~> 5.0`) |
