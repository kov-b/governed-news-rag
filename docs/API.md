# For developers

Try it against your own copy (`make demo`, then http://localhost:8000). There, `/openapi.json` describes every field.
In the public demo the same addresses work, with its daily limits.

## Ask a question

```bash
URL=http://localhost:8000
TOKEN=$(curl -s $URL/demo/token -H 'Content-Type: application/json' -d '{"identity": "acme_corp:restricted"}' | jq -r .access_token)
curl -s $URL/v1/query -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question": "What reserve limit does record ACM-2066 set for Busan Transshipment Pier?"}'
```

| Field of the reply | What it is |
|---|---|
| `answer.rendered_text` | The answer as plain text, with [1] for its first source |
| `answer.sentences` | The same in pieces: each `text` with the `source_ids` that carry it |
| `answer.citations` | The passages behind it. Each was really found for this person |
| `abstained`, `abstain_reason_type` | Whether the app says that it can't answer, and why: `no_evidence`, `out_of_scope`, `tool_error`... |
| `data_as_of`, `stale_warning` | How new the newest event is, and whether that is too old |
| `budgets` | Tokens, dollars and milliseconds that the question took |

Who is asking comes from the token alone. There is no field for your own company or role, and an unknown field is an error.
A follow-up sends `thread_id` where conversations are kept, or up to three `earlier_questions` where nothing is, as in the demo.

## Bring a document along

Where it is switched on (`OWN_DOCUMENT_ENABLED=true`, as in the demo), a question may have one short document with it:

```bash
curl -s $URL/v1/query -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "question": "What is the salary budget for 2027?",
  "own_document": {"title": "Salary budget 2027", "text": "The board has approved US$48.6 million for salaries in 2027.",
                   "company": "acme_corp", "role": "restricted"}}'
```

| Field | What goes in |
|---|---|
| `title` | 1 to 80 characters. The answer names it as "Your document: ..." |
| `text` | 20 to 3,000 characters, as plain text |
| `company` | Whose it is: `acme_corp` or `beta_bank`. It doesn't say who is asking |
| `role` | Who may read it there: `public`, `analyst` or `restricted` |

It counts for this one question and isn't kept, so send it again with the next. As a source it has the `source_type` `own_document`. Somebody who
may not read it gets the same reply as without it. Where it is switched off, the answer is 422.

## The same as a stream

`POST /v1/stream` takes the same body and sends [AG-UI](https://docs.ag-ui.com) events, one JSON object a line, as server-sent events:

| Event | When |
|---|---|
| `RUN_STARTED` | At once, with `threadId` and `runId` |
| `STEP_STARTED`, `STEP_FINISHED` | Around each step: `input_guard`, `parse_intent`, `compare_limits`, `plan_tools`, `name_the_biggest`, `rerank_and_compact`, `generate_cited_answer`, `verify_citations`... |
| `TOOL_CALL_START`, `_ARGS`, `_END`, `_RESULT` | Around each search. The result is a count, never a text |
| `TEXT_MESSAGE_START`, `_CONTENT`, `_END` | The answer, only after its sources have been checked |
| `CUSTOM` | `found`: titles of the best passages, before anything is checked. Later `citations`, and `run_summary` with the totals and the reason for a refusal |
| `RUN_FINISHED` or `RUN_ERROR` | The end. An error has a `message` for people and a `code` |

A line with a colon every 15 seconds keeps the connection open.

## When it fails

Every failure has the same form: `{"detail": "a sentence for people", "code": "a_word_for_programs"}`.

| Status | `code` | What to do |
|---|---|---|
| 401 | `not_signed_in` | Get a new token. They last 15 minutes |
| 404 | `not_found` | Also for something that exists and belongs to somebody else |
| 413, 422 | `too_large`, `invalid_request` | Change the request |
| 429 | `too_many_requests` | Wait. With `Retry-After`, that many seconds |
| 503 | `unavailable` | Try again later. The day's money may be spent: `/status` says so |

## The tools without the app

The three tools speak the Model Context Protocol, versions 2026-07-28 and 2025-11-25, at `/mcp` with a token from `/demo/tool-token`.
The page has a command that adds them to Claude Code, and [one script](../examples/claude_code) brings the Skill along.
