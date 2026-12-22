# ADR-009: Cloud Deployment, Internal MCP Isolation, Image Packaging, FinOps & AWS Parity

- **Status:** Accepted (`Phase 8`, `2026-12-13`)
- **Context:** Deploy `gdelt-intel-rag` as reproducible, scale-to-zero Cloud Run services (`api`, `mcp`) and scheduled GDELT ingestion jobs (`ingest`, `migrate`) with near-zero idle spend, strict IAM isolation, keyless GitHub Actions deployment, and documented 1-to-1 AWS parity (`§P8`, `§S10`).

## Decisions

1. **Internal-Only MCP Service + Dual Identity (`MCP_USE_GOOGLE_ID_TOKEN=true`):**
   - `gdelt-intel-mcp` uses `ingress = "INGRESS_TRAFFIC_INTERNAL_ONLY"` with `roles/run.invoker` granted exclusively to `api-sa` (zero `allUsers`).
   - `gdelt-intel-api` attaches **Direct VPC egress** (`egress = "ALL_TRAFFIC"` through a `private_ip_google_access` subnetwork) and sends both `X-Serverless-Authorization: Bearer <google-id-token>` (for Cloud Run IAM) and `Authorization: Bearer <mcp-jwt>` (for tenant/role/scope claims).
   - **Trade-off vs `ingress = "ALL"`:** `ALL_TRAFFIC` over Direct VPC egress adds slight NAT/VPC subnet configuration vs `ingress = "ALL"` + IAM-only invocation, while preventing internet exposure even if IAM bindings were misconfigured. Both patterns avoid Cloud NAT when VPC endpoints/Private Google Access suffice, or can toggle `enable_direct_vpc_egress = false` cleanly.

2. **Baked ONNX Models & Image Size Accounting (`gdelt-intel-rag:v1.0`):**
   - Multi-stage `python:3.12-slim` image runs as non-root `UID 10001` (`appuser`), uses `uv sync --frozen --no-dev --no-editable` (zero compilers, zero PyTorch/CUDA), and pre-bakes exact evaluated `BAAI/bge-small-en-v1.5` (`384-d`) + `BAAI/bge-reranker-base` into `/opt/fastembed_cache` (`HF_HUB_OFFLINE=1`) so cold starts never hit HuggingFace Hub.
   - **Trade-off:** Compressed OCI transfer size pushed to Artifact Registry is `1,228.8 MB` (`~1.2 GB < 1.5 GB`), while uncompressed layer sum is `1,695.49 MB` because FP32 `BAAI/bge-reranker-base` ONNX weighs `1.04 GB` alone. Preserving exact FP32 weights keeps bit-for-bit retrieval/abstain parity with `v0.3`/`v0.4` locked `TEST` (`ABSTAIN_RERANK_THRESHOLD = 0.002`) rather than silently swapping to a smaller quantized reranker before re-evaluation.

3. **FinOps-First Storage Defaults & Keyless CI/CD:**
   - Default `db_provider = "external"` (Neon/Supabase free PG+pgvector) and `cache_provider = "external"` (Upstash free Redis) keep monthly portfolio cost `~$0.20–$1.00/mo` with `$15` budget alerts (`50% / 90% / 100%`), while optional `cloudsql` (`deletion_protection = true`, private IP, SSL) and `memorystore` (`auth_enabled = true`, TLS) remain toggleable modules.
   - GitHub Actions uses **Workload Identity Federation** (`assertion.repository == var.github_repository`) — zero JSON service account keys exist anywhere.

4. **AWS Parity (`§S10`):**
   - Full 1-to-1 AWS equivalents (`ECS Fargate`/`App Runner`, `Aurora PostgreSQL`, `ElastiCache Valkey`, `EventBridge Scheduler`, `Athena`, `Secrets Manager`, `GitHub OIDC IAM Role`, `ADOT`) are documented in `infra/README.md §7`.
