# Technical overview

*For engineers, in the usual terms. [How it works](HOW_IT_WORKS.md) follows one question through the system in plain words.*

An agent and its evaluation, over governed retrieval: a LangGraph state machine plans tool calls before it reads any context, or hands a free question to Claude in a tool loop, an MCP server runs them under the caller's own token, and PostgreSQL enforces access in
the query and again by row-level security.

| Layer | What it is | Where |
|---|---|---|
| Dense retrieval | `bge-small-en-v1.5` (384 dimensions, ONNX on CPU), pgvector HNSW with cosine distance and iterative scan, so that the access predicate doesn't starve the result | [`retrieval/dense.py`](../src/gdelt_intel/retrieval/dense.py) |
| Sparse retrieval | PostgreSQL full-text search on a GIN index, ranked with `ts_rank_cd`. It isn't BM25 | [`retrieval/sparse.py`](../src/gdelt_intel/retrieval/sparse.py) |
| Fusion | Reciprocal rank fusion, k = 60 | [`retrieval/hybrid.py`](../src/gdelt_intel/retrieval/hybrid.py) |
| Exact ID lookup | Record and event numbers are matched as written, and stay above the ranking | [`retrieval/exact.py`](../src/gdelt_intel/retrieval/exact.py) |
| Reranking | Cross-encoder `ms-marco-MiniLM-L-12-v2` on CPU. Its score is also the cut-off for declining | [`retrieval/reranker.py`](../src/gdelt_intel/retrieval/reranker.py) |
| Authorization | One ACL predicate, inside every statement before `ORDER BY` and `LIMIT` | [`retrieval/access.py`](../src/gdelt_intel/retrieval/access.py) |
| Row-level security | Policies on `documents`, `chunks` and `artifacts`. The context is set with `set_config(…, true)`, so it is local to the transaction and can't leak through a connection pool | [`db/rls.py`](../src/gdelt_intel/db/rls.py), [`0001_init.sql`](../db/migrations/0001_init.sql) |
| Agent | LangGraph, one node per step. The plan is fixed from the question alone (plan-then-execute), which is what keeps injected text from changing the trajectory. A second lane, behind a setting, is a tool loop with a check of every quote | [`agent/graph.py`](../src/gdelt_intel/agent/graph.py), [`steps/plan.py`](../src/gdelt_intel/agent/steps/plan.py), [`steps/freely.py`](../src/gdelt_intel/agent/steps/freely.py) |
| Tools | A stateless MCP server with three read-only tools. Token exchange for a narrower audience, schemas without identity fields, a manifest pinned by hash | [`mcp_server/`](../src/gdelt_intel/mcp_server) |
| Generation | Claude Haiku 5.5 with structured outputs: sentences with chunk IDs | [`llm/claude.py`](../src/gdelt_intel/llm/claude.py) |
| Grounding | Deterministic checks of every citation, date, record number and figure. Counts are checked against the row that a sentence names | [`agent/guardrails.py`](../src/gdelt_intel/agent/guardrails.py), [`agent/counts.py`](../src/gdelt_intel/agent/counts.py) |
| Evaluation | Four setups on the same questions, code graders first and an LLM judge where code can't tell, Wilson and bootstrap intervals, exact McNemar tests for pairs, a test split that runs once per model | [`evals/`](../evals) |
| Observability | OpenTelemetry spans with the GenAI conventions, across the MCP boundary by W3C trace context. No prompts or content | [`observability/`](../src/gdelt_intel/observability) |

## One real question, step by step

"What ceiling does record ACM-2032 set, and what was in the news in Singapore on 1 December?", asked on 27 December. It took 8.0<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#seconds]--> seconds and cost US$0.0017<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#cost_usd]-->.

| Step | Milliseconds | |
|---|---:|---|
| Claude reads the question | 2,956<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#steps_ms.parse_intent]--> | ████████████ |
| Two searches at the same time, through the MCP server | 66<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#steps_ms.call_mcp_tools]--> | █ |
| Reranking on the CPU | 903<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#steps_ms.rerank_and_compact]--> | ████ |
| Claude writes the answer | 4,065<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#steps_ms.generate_cited_answer]--> | ████████████████ |
| Every source and figure is checked | 2<!--[src:evals/results/trace__2026-12-27T21-10-17Z.json#steps_ms.verify_citations]--> | █ |

So nearly all of the time is Claude's, and two requests one after the other. The second look, for somebody in danger, runs beside the first. [The whole trace](../evals/results/trace__2026-12-27T21-10-17Z.json), with every span, comes out of the app's own OpenTelemetry setup, and has no word of the question or the answer in it.

**Why the package is called `gdelt_intel`.** [GDELT](https://www.gdeltproject.org/) is the public database of world news that the events come from, and the project began as a tool for it. The company files and the access rules came later. The
name stayed, since every import and every saved result has it.
