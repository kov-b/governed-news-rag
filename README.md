# Governed News RAG

Ask a question about world events and get an answer with dates and sources, or a plain "not enough evidence".

It searches two things at once: public news events from [GDELT](https://www.gdeltproject.org/), and a company's own
confidential briefings. The second part is what makes it hard. One customer must never see another's documents, and an
instruction hidden inside a document must never change what the agent does. Most of this repository is about those two
problems, and about measuring whether the answers are any good.

![Architecture](docs/architecture.png)

## How it works

1. **Collect.** GDELT publishes every 15 minutes. Events and company documents go into PostgreSQL with pgvector, each row
   tagged with who may read it.
2. **Search.** Vector search and keyword search run together, then a reranker sorts the results. The access rule is inside
   the SQL, before the limit, so a forbidden row is never fetched and filtered later.
3. **Plan, then read.** The agent (LangGraph) decides which tools to call before it reads any document. Text it reads later
   can't add a tool call.
4. **Use tools.** Two read-only tools sit behind an MCP server. Each call carries a short-lived token, and every allow and
   deny is logged.
5. **Check, then answer.** Each citation must match something the tools really returned. Only then does text reach the page.

## How it uses Claude

- **Claude is the default model**, through the Anthropic Python SDK ([`llm/claude.py`](src/gdelt_intel/llm/claude.py)).
  Answers come back as typed objects, refusals are handled as refusals, and Gemini or a local model can be swapped in.
- **The tools are an MCP server** with an Agent Skill that tells Claude how to use them
  ([`skills/gdelt-event-research`](skills/gdelt-event-research/SKILL.md)).
- **Why it's set up this way:** [ADR-010](docs/adr/ADR-010-claude-default-llm-and-mcp-skills.md).

## Results

Measured on 210<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.test]--> held-out questions. These runs
used Gemini; **Claude hasn't been measured yet**, and its results will sit beside these when it has.

| Version | Finds the right source (recall@5) | Sticks to its sources | Leaks between customers |
|---|---:|---:|---:|
| Vector search only | 0.408<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> | 94.2%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_corrected]--> | 0<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]--> |
| Plus keyword search and reranking | 0.504<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> | 95.7%<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.faithfulness_corrected]--> | 0<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.rbac_leak_count]--> |
| Plus the agent and MCP | 0.454<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]--> | 96.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.faithfulness_corrected]--> | 0<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.rbac_leak_count]--> |

Three things are worth saying out loud:

- Adding the agent made search slightly worse, not better.
- It is too cautious. It declined 39.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]-->
  of the questions it had the evidence to answer, and only 26.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.answer_correctness]-->
  of them got an answer judged correct. It rarely makes things up, but it says "not enough evidence" too often.
- The plain vector search version did better on that last score, 33.1%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]-->. The
  two confidence ranges overlap, so it may be chance, but the agent hasn't earned its extra steps on correctness yet.

Every number here is checked against its results file by [a script](scripts/claims.py), which fails the build if they
disagree. More in [BENCHMARKS.md](BENCHMARKS.md).

## Try it

You need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
cp .env.example .env   # set ANTHROPIC_API_KEY and LLM_MODEL=claude-opus-5-6
make up                # PostgreSQL and Redis
make demo              # a small sample of data, then http://localhost:8000/ui
```

The first start takes about a minute. Try the same confidential question as `acme_corp` and then as `beta_bank`.
`make check` runs the tests.

To measure it on Claude yourself (it costs money): add your key as the repository secret `ANTHROPIC_API_KEY`, then run
**Actions → Eval on Claude**. The same run on your machine is [`scripts/claude_eval.sh`](scripts/claude_eval.sh).

## What it doesn't do

- The company documents are made up. There is no real customer data here.
- It hasn't been deployed to the cloud. The Terraform is written and validated, not applied.
- The examples that check the grading model were labelled by an automated audit, not by people.

## How it was built

With AI coding agents, Google Antigravity and then Claude Code, working from a [written spec](docs/PROJECT_SPEC.md).
Decisions are in [`docs/adr`](docs/adr/), and what went wrong along the way is in the
[engineering log](docs/engineering_log.md) and [debug journal](docs/debug_journal.md).

## More

[Technical overview](docs/OVERVIEW.md) · [Architecture](docs/architecture.md) · [Security](SECURITY.md) ·
[Benchmarks](BENCHMARKS.md) · [Changelog](CHANGELOG.md)
