# The public demo

All of the demo is in one container on Google Cloud Run. One of them is always awake, and Google adds up to two more in a rush.
This page says what is in it, what protects it, how to put your own copy online, and what a real customer would need instead.

```mermaid
flowchart LR
    V[Visitor] -- https --> G[Google's front door]
    M[Visitor's own<br/>Claude Code] -- https --> G
    G --> A
    subgraph one container
        A[App and page] -- "short-lived token" --> T[MCP server]
        T --> P[(PostgreSQL<br/>data loaded<br/>while building)]
        A --> R[(Redis<br/>limits only)]
    end
    A --> C[Claude]
```

**Why one container.** The demo's data never changes and nothing a visitor does is kept. So the database is filled while the image
is built, and every start is the same clean start. For an app that people work with it would be wrong, because
everything new would be gone after a restart.

## Put it online

You need a Google Cloud account with billing and a Claude API key. In [Cloud Shell](https://shell.cloud.google.com), with this
repository cloned:

```bash
bash deploy/cloud-run.sh
```

It makes a project of its own unless you have chosen one, asks for the key once, builds, deploys, and then checks the result from outside, as a visitor: that nobody can fake their
address, that Acme finds its secret and Beta doesn't, and that Claude answers. Run it again to update. Nothing is ever deleted.

- **Cost:** about US$26 a month when it is always awake (`ALWAYS_ON=1`), by Google's prices in December 2026 for 2 processors and
  2 GB. With `ALWAYS_ON=0` it sleeps while nobody visits and costs next to nothing, but the first visitor waits. Claude comes on
  top, and each container may spend US$1 a day on it.
- **To take it down:** `gcloud run services delete governed-news-rag --region us-west1`, or delete its project

On your own computer: `docker build -f deploy/Dockerfile -t demo .` and `docker run --rm -p 8080:8080 -e ANTHROPIC_API_KEY demo`

## What protects it

It is open to strangers and paid by one person. With `APP_ENV=demo` the app doesn't even start unless all three daily limits are set.

| What could go wrong | What happens instead |
|---|---|
| Somebody runs up the bill | US$1 and 1,000 questions a day for everyone, 100 for one visitor. Every container counts on its own and begins anew when it restarts, and there are never more than three. The last line is the credit at Anthropic, which is paid in advance. Each question is counted before Claude is asked, so breaking it off doesn't make it free. |
| Somebody fakes their address to get more | Only the address that Google saw counts. What a visitor writes into the header is ignored. |
| One visitor uses up everybody's day | Their own limit is checked first. |
| A crowd comes at once | Each container answers six questions at a time, and twelve wait. Google adds up to two containers. Whoever still finds no room is told so, and the page asks again by itself for half a minute. |
| Somebody signs in as an administrator | There is no way to. The routes that write don't exist in the demo. |
| A visitor sees another visitor's questions | Nothing is saved. Each visitor is a new person in the company they chose. |
| Code gets into an answer | The page may only run its own script, and shows answers as plain text. |
| Claude can't be reached | The page says that the fault is ours. It never passes for "not enough evidence". |
| Someone breaks into one part | New passwords at every start. Only the app has the Claude key. |

Tests: [`test_public_demo.py`](../tests/unit/test_public_demo.py). What going public brought to light is in
[the audit](AUDIT.md#what-going-public-brought-to-light).

## For a real customer

Same code, other surroundings. The two services are separate programs already, and each reads its addresses from the environment.

| Here | There |
|---|---|
| PostgreSQL and Redis inside the container | Managed ones (such as Cloud SQL and Memorystore), with backups, in a private network |
| Both services in one container | One service each, so that they can grow separately. The MCP server isn't reachable from outside. |
| Visitors pick who they are | The company's own sign-in issues the tokens |
| Nothing is kept. For a follow-up the page sends the last questions along | Conversations, feedback and the audit log are kept as long as the contract says |
| Up to three containers, each with limits of its own | As many as needed. The limits already live in Redis, so with one Redis for all they hold for all. |
| `APP_ENV=demo` | `APP_ENV=prod`: no page for picking a person, admin routes for the customer's administrators |
