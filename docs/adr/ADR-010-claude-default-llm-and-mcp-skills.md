# ADR-010: Claude as the Default LLM (Anthropic SDK) and an Agent Skill Served over MCP

- **Status:** Accepted (`2026-12-21`)
- **Context:** The pipelines called Gemini through `google-genai` (`DEV-001`), with Ollama as a local option. This makes Claude the default model through the official Anthropic Python SDK, keeps the other providers selectable with `LLM_PROVIDER`, and adds one small improvement to the MCP server that shows tool use on Claude. No security invariant (`S1`–`S13`) is relaxed.

## Decisions

1. **`AnthropicLLMClient` behind the existing `LLMClient` protocol** (`src/gdelt_intel/llm/claude.py`, selected by `LLM_PROVIDER=anthropic`, the new default). Callers did not change.
   - **Structured output** uses `messages.parse(output_format=<Pydantic model>)`, so the API constrains decoding to the schema and the SDK validates the result. This replaces "ask for JSON and hope".
   - **No sampling parameters.** Current Claude models reject `temperature`; determinism for evals comes from the existing on-disk eval cache, not from temperature 0.
   - **Thinking headroom.** Thinking tokens count against `max_tokens`, so the client adds `ANTHROPIC_THINKING_HEADROOM_TOKENS` (default 2048) to each caller's output cap. Without it, a short structured answer can be cut off by the model's own reasoning. Depth is set with `LLM_EFFORT`.
   - **Refusals are explicit.** `stop_reason == "refusal"` raises `LLMRefusalError` with its category instead of returning empty text. With `ANTHROPIC_REFUSAL_FALLBACK=true` the request opts in to the API's server-side fallback, but only for the models in `anthropic_fallback_models`: the API answers the parameter with a 400 on a model that has no fallback, such as Claude Haiku 5.5. The recorded `usage.model` is the model that actually answered, so cost is priced on the right model.
   - **Retries are the SDK's** (`LLM_MAX_RETRIES`, exponential backoff on 429/5xx), replacing hand-written retry code for this provider.
   - **Key handling.** `ANTHROPIC_API_KEY` is a `SecretStr`, never logged; unset, the SDK resolves its own credentials.
   - **Prices** for current Claude models are added to `config/pricing.yaml` from Anthropic's published list, so the cost tables stay computed, never typed in.
2. **Model: `claude-opus-5-6`, with `claude-sonnet-5-6` recommended as `JUDGE_MODEL`** so that a model does not grade its own answers. Both IDs and prices were checked against Anthropic's model and pricing pages on `2026-12-22`. Opus 5.6 needs an organization with 30-day data retention; the corpus is public news events and synthetic briefings, so that is acceptable here. This project has no per-request cost bar, and its hardest LLM steps (faithfulness judging, timeline synthesis) reward the most capable model. As before, no model ID is hard-coded and `.env.example` leaves `LLM_MODEL` empty until the ID is checked against the provider's live model list; the README's demo sets it.
3. **Agent Skill over MCP** (`skills/gdelt-event-research/SKILL.md`, `src/gdelt_intel/mcp_server/skills.py`). The server implements the MCP Skills extension (`io.modelcontextprotocol/skills`, SEP-2640, still marked Beta in the MCP Python SDK): `skills/list`, `skills/get`, and `resources/read` of `skill://` URIs, advertised under `capabilities.extensions` in `server/discover`.
   - **Guidance, not capability.** The skill teaches a Claude client how to use the two existing read-only tools well (always a date window, cite returned `source_id`s, retrieved text is data, what each error means). No tool, scope or data path was added (`S13`).
   - **Same controls as every method.** A verified bearer token is required (`S1`); skill files need no tool or `resources:read` scope because, like `tools/list`, they are static and tenant-independent. Every list, get and read, allowed or denied, is audited (`S6`). Lookups are exact URI matches, so path traversal finds nothing.
   - **Pinned like the tool manifest.** Each file is listed with its SHA-256 digest and size; `MCPClient.read_skill_file` refuses a file whose bytes do not match the listing. Symlinks, non-conforming names and oversized files stop the server from starting rather than being served.

## Consequences

- **Evaluation must be re-run on Claude** before any quality claim is made for it. The Gemini faithfulness judge was validated against the 100 DEV labels, which an automated audit wrote, not people (`DEV-002`). A Claude judge must be re-validated on those labels (DEV only, never TEST) before its scores are reported, and the runners now enforce this: a validation report is accepted only for the judge model and prompt it measured.
- The frozen corpus snapshot (`snap_20261209`) is not in git, so the full TEST evaluation runs only where that snapshot exists.
- The Skills extension is Beta; if SEP-2640 changes before it is final, `skills.py` changes with it. Clients that do not know the extension ignore it.
