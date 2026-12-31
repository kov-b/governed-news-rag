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

Then, once, so that somebody is told when it breaks and new versions go online by themselves:

```bash
bash deploy/setup.sh
```

It asks for an e-mail address and the repository on GitHub, shows what it would change, and changes it when you say yes. At the end it
prints four lines to paste for GitHub.

- **Cost:** about US$26 a month when it is always awake (`ALWAYS_ON=1`), by Google's prices in December 2026 for 2 processors and
  2 GB. With `ALWAYS_ON=0` it sleeps while nobody visits and costs next to nothing, but the first visitor waits. Claude comes on
  top, and each container may spend US$1 a day on it.
  `deploy/setup.sh` adds next to nothing. The two sites are watched within what Google gives for free. The alerts are free until
  September 2027 at the earliest, and then about US$3 a month by the prices Google has announced. Every release leaves an image behind, so
  that you can go back to it: US$0.10 a month for each GB, in December 2026. Nobody deletes them for you. And a demo that is watched every minute never sleeps.
- **To take it down:** `gcloud run services delete governed-news-rag --region us-west1`, or delete its project

On your own computer: `docker build -f deploy/Dockerfile -t demo .` and `docker run --rm -p 8080:8080 -e ANTHROPIC_API_KEY demo`

## How it is run

`deploy/setup.sh` sets this up. So far it has been tried with stand-ins for Google and GitHub, not yet with the real ones.

| | How |
|---|---|
| **A new version** | Until now by hand, in Google's Cloud Shell: [`cloud-run.sh`](../deploy/cloud-run.sh) builds main, puts it online and then checks it from outside. So visitors can meet a bad version before the check does. With the four lines of `setup.sh` at GitHub, [the workflow](../.github/workflows/deploy.yml) does it when somebody starts it, and after each change on main once it is told to. The new version then starts beside the old one, where no visitor gets, and has to pass the check first. [`release.sh`](../deploy/release.sh). That way hasn't been used yet: every run of it was skipped, because the lines aren't set. |
| **The way back** | `bash deploy/rollback.sh`, about a minute. Every version says which one it replaced. |
| **No key at GitHub** | GitHub vouches for the workflow, and Google lets it in for this one task. It has to be this repository, its main branch and [this one workflow](../.github/workflows/deploy.yml). [`release.tf`](../infra/release.tf) |
| **Somebody is told** | An e-mail when the site is down, when questions end with an error, when answers are slow, when Claude doesn't answer, when the day's limit is reached, and when Google costs too much. [What each one means](RUNBOOK.md) |
| **A page with charts** | Questions, errors, seconds, limits, and whether visitors said that an answer helped. The app writes no question, answer or address into the log. Google notes the address of every request there by itself, and keeps it for 30 days. |

What surrounds the service is written down in [`infra/`](../infra/main.tf), for Terraform: a program that compares a description with what is
there, and changes what differs. The service itself belongs to `deploy/cloud-run.sh`, so that a release never waits for Terraform.

## What protects it

It is open to strangers and paid by one person. With `APP_ENV=demo` the app doesn't even start unless all three daily limits are set.

| What could go wrong | What happens instead |
|---|---|
| Somebody runs up the bill | US$1 and 1,000 questions a day for everyone, 100 for one visitor. Every container counts on its own and begins anew when it restarts, and there are never more than three, except for the minutes of a release. The last line is the credit at Anthropic, which is paid in advance. Each question is counted before Claude is asked, so breaking it off doesn't make it free. |
| Somebody fakes their address to get more | Only the address that Google saw counts. What a visitor writes into the header is ignored. |
| One visitor uses up everybody's day | Their own limit is checked first. |
| A crowd comes at once | Each container answers six questions at a time, and twelve wait. Google adds up to two containers. Whoever still finds no room is told so, and the page asks again by itself for half a minute. |
| Somebody signs in as an administrator | There is no way to. The routes that write don't exist in the demo. |
| A visitor sees another visitor's questions | Nothing is saved. Each visitor is a new person in the company they chose. |
| Code gets into an answer | The page may only run its own script, and shows answers as plain text. |
| Claude can't be reached, or is slow | It is asked three times at most, and a question ends after a minute. The page says that the fault is ours. It never passes for "not enough evidence". |
| Somebody types that they can't go on | They get numbers to call, not "outside the scope". A list of words is looked at first. Beside every other question Claude gets a small second request that asks only this. [How well that works](EVALUATION.md#somebody-in-danger), [test](../tests/unit/test_care.py) |
| Somebody wants to put their own version online | A change has to be on the main branch of this repository first. A pull request can't release anything, whatever its branch is called. |
| Someone breaks into one part | Each part is a Linux user of its own. The tool server can't read the Claude key or the key that signs the badges, and neither it nor the app can become the database's administrator. The passwords are new at every start. |

## How many people it can answer

Tried on one container with a stand-in for Claude, so it cost nothing. Each person asked again as soon as an answer was there,
and no question came twice.

| People at once | Answers a minute | Typical wait, in seconds |
|---|---|---|
| 1 | 10.4<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[0].answers_per_minute]--> | 6.0<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[0].median_seconds]--> |
| 6 | 39.5<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[1].answers_per_minute]--> | 7.6<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[1].median_seconds]--> |
| 12 | 43.0<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[2].answers_per_minute]--> | 14.5<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[2].median_seconds]--> |

The two processors are the limit, at 1.69<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[2].processors_busy]--> of 2 busy: putting the passages in order happens
on them. That part would become a service of its own first. `python3 deploy/crowd.py --help` says how to repeat it.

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

An earlier version of this project ran split up like this at Google once, and was taken down the same day. Three things showed only there:

- **The MCP server can't simply be closed to the internet.** The app then got a 404 from it, because calls between two services leave the
  private network unless all traffic is led through it. What worked: it has an address, and lets in nobody but the app's own account.
- **The smallest database has too few connections** when several containers start at once.
- **Rights arrive later than what needs them.** The first start failed because the containers couldn't read their passwords yet.

That setup isn't in this repository.
