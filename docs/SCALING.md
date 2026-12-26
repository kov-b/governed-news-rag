# From two companies to 500

The demo has two companies. This page is about what happens to the same code with 500 in one database: what broke, what was changed, and what a
company should change next. Everything was measured on one ordinary computer, with [`evals/scale.py`](../evals/scale.py).

## What broke, without a word

500<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#companies]--> companies, 249,744<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#passages_of_companies]--> passages of theirs and 50,997<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#passages_of_news]--> of public news in one table. Every company has documents much like everybody else's.
Nobody ever got a passage of another company, before or after: that rule stands inside each query. But this did happen:

| Search by meaning, small companies | Before | Told to look further | Now |
|---|---|---|---|
| Their own best passages that were found | 88.6<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.own_files_found]-->% | 98.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.own_files_found]-->% | 100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.own_files_found]-->% |
| Questions with fewer results than asked for, of 60<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.questions]--> | 14<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.fewer_than_asked]--> | 0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.fewer_than_asked]--> | 0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.fewer_than_asked]--> |
| Time, in the middle | 90<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.p50_ms]--> ms | 152<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.p50_ms]--> ms | 19<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.p50_ms]--> ms |

**Why.** A vector index looks at the nearest neighbours of a question first, and only then at whose they are. With 500 companies nearly all of them belong
to others, and the search gives up before it has found one's own. No error, no log line: a document is just missing from the answer. With two companies
nobody can see it.

**Now** there are two searches in one statement. A company's own passages are few, so they are compared one by one and none can be missed. Only the news,
which is the same for everybody, uses a vector index. The index over everything is gone: 587<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#index_over_everything_mb]--> MB, against 99<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#index_of_the_news_mb]--> MB for the news alone.
([`retrieval/dense.py`](../src/gdelt_intel/retrieval/dense.py), and the other sizes of company [below](#all-numbers))

**The search by words was slow for another reason.** It found the right passages, in 360<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#by_words.p50_ms_without_leave]--> ms. PostgreSQL's row security, our second lock, makes the database
check who may read a row before it compares any words, because it isn't sure that the comparison gives nothing away. So it read all the news, every
time. The comparison only says yes or no, so we vouch for it (`LEAKPROOF`, in [`db/roles.sql`](../db/roles.sql)), and the index is used: 65<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#by_words.p50_ms]--> ms, and the same results in the same
order in 60<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#by_words.same_found]--> of 60<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#by_words.questions]--> questions. The slowest twentieth still takes 593<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#by_words.p95_ms]--> ms or more: words that stand in very many news items. On a managed database where nobody may set this, leave it out: the answers are the same, only slower.

## How it looks in a company

```mermaid
flowchart LR
    P[People] --> I[Your sign-in<br/>Okta, Entra ID, Google]
    I -- "signed token:<br/>company, role" --> A
    subgraph S[Stateless, as many as needed]
        A[API and agent] -- "exchanged token" --> M[MCP server]
    end
    A --> C[Claude<br/>API, Bedrock<br/>or Google Cloud]
    M --> R[(PostgreSQL<br/>read copies)]
    W[(PostgreSQL<br/>main)] --> R
    F[SharePoint, Drive,<br/>tickets, files] --> K[Connectors:<br/>text, access, deletions]
    K --> W
    X[Claude Code and<br/>other MCP clients] --> M
    A -. "times, prices, refusals;<br/>never texts" .-> O[Metrics, alarms,<br/>evaluation of samples]
```

The two processes in the middle keep nothing between two questions, so more of them can run side by side. The demo has the same shape, with
everything inside one container.

## What to change, and when

| When | Change | Not before, because |
|---|---|---|
| more than one copy of the app runs | the shared limits and the day's budget in Redis (built in, off in the demo) | one copy can count alone |
| connections run out | a connection pooler in transaction mode. Who is asking is set inside each transaction, so it is safe | one more part to run |
| one company alone has so many passages that comparing them takes too long | a partition or an index of its own, for that company only | the largest here has 12,142<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#largest_company]--> passages, and its size is searched in 32<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.large.p50_ms]--> ms |
| a law or a contract asks for it | a database for each company | 500 databases are 500 upgrades |
| answers must not leave a region | Claude through Bedrock or Google Cloud in that region ([`llm/claude.py`](../src/gdelt_intel/llm/claude.py) is the only place that knows) | |

**Permissions are the hard part, not the size.** Roles in a real company change every day. The connector has to bring along who may read a file, and
has to notice when that ends. Here the role comes with the token and the rights with the document; neither is synchronised with a real source yet.

## All numbers

Found: of the 20 best passages that a look at every single one gives. In brackets: of those that are the company's own.

| Company | Before | Told to look further | Now |
|---|---|---|---|
| small, under 300 passages | 50.7<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.found]-->% (88.6<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.own_files_found]-->%), 90<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.p50_ms]--> ms | 67.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.found]-->% (98.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.own_files_found]-->%), 152<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.small.p50_ms]--> ms | 92.7<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.found]-->% (100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.own_files_found]-->%), 19<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.p50_ms]--> ms |
| medium | 76.3<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.medium.found]-->% (91.4<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.medium.own_files_found]-->%), 69<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.medium.p50_ms]--> ms | 80.5<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.medium.found]-->% (95.4<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.medium.own_files_found]-->%), 80<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.medium.p50_ms]--> ms | 97.8<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.medium.found]-->% (100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.medium.own_files_found]-->%), 22<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.medium.p50_ms]--> ms |
| large, over 2,000 | 90.2<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.large.found]-->% (94.5<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.large.own_files_found]-->%), 20<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.large.p50_ms]--> ms | 91.9<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.large.found]-->% (95.3<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.large.own_files_found]-->%), 23<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index_deeper.large.p50_ms]--> ms | 99.4<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.large.found]-->% (100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.large.own_files_found]-->%), 32<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.large.p50_ms]--> ms |

Now nothing of one's own is missed. What is still missed is news: its index is approximate, and for a question about a company's own files the news is far away anyway.

**What this isn't:** real companies. The documents are copies of the demo's, moved a little at random, the questions are made from them, and one question
was asked at a time. Claude had no part in it.

**To repeat it:** start a database of its own with [`db/init_db.sh`](../db/init_db.sh) as its first script, as in [`docker-compose.yml`](../docker-compose.yml) but on
another port, run the migrations, then `python -m evals.scale fill` and `python -m evals.scale measure`. It needs the documents of the evaluation, and
Claude not at all.
