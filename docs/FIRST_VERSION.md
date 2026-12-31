# What the first version taught

This project was built twice. The first version, in December 2026 and on another model, had an agent, a tool server, a cache and 248 passing tests, and gave few right answers. Here is what it taught. What was
wrong with it stands in [the audit](AUDIT.md).

## Finding more isn't answering more

Each step below is one that many teams take, and in the order in which they take it.

| | Right source among the first five | Right answers | Said no although it could have answered |
|---|---:|---:|---:|
| Search by meaning | 40.8%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> | 33.1%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]--> | 46.9%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.false_abstention_rate]--> |
| Also by words, then ranked by a second model | 50.4%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> | 30.0%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.answer_correctness]--> | 46.2%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.false_abstention_rate]--> |
| An agent with tools on top | 45.4%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]--> | 26.2%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.answer_correctness]--> | 39.2%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]--> |

*210<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#dataset.n]--> test questions, Gemini 3.5 Flash-Lite. They are other questions than today's, so don't compare these numbers with the ones in the README.*

More technology didn't help, because nobody had read the wrong answers. When they were read, the cause was plain: people ask for "control record ACM-2048", and search took the number for two ordinary words.
[That one repair](EVALUATION.md#how-search-was-fixed) did more than all the steps above.

## The tuned version won in practice and lost in the test

Letting a model rewrite each question first looked like progress. With the practice questions the right source was among the first five in 55.4%<!--[src:evals/results/history/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.recall_at_5]--> of the cases, up from 50.0%<!--[src:evals/results/history/v0.2b_hybrid_rerank_dev__2026-12-09T22-01-00Z.json#metrics.recall_at_5]-->.
In the test it fell from 50.4%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> to 45.0%<!--[src:evals/results/history/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.recall_at_5]-->. The rewriting had dropped dates, and a question about South Korea came back with news from Kyrgyzstan.

That is why today's final test is locked, and was taken once.

## Break it on purpose

A safety net that nobody has fallen into may have a hole. So the access rule was weakened in a branch made for it. The build stopped, with 5<!--[src:evals/results/history/regression_gate_demo.json#tests_failed]--> failing tests, and nobody could have merged it.
The same was done to [today's version](#and-todays-version).

## Switch parts off on purpose

With the tool server gone, the first version ran in circles until a limit stopped it. No test had shown that, because every test had a tool server. It was repaired, and [a test](../tests/unit/test_backpressure.py) holds it.

## Rehearse the bad day

- **A lost database.** A copy with 3,248<!--[src:evals/results/history/restore_drill_20261213T043809Z.json#source_counts.documents]--> documents was restored in 3.5<!--[src:evals/results/history/restore_drill_20261213T043809Z.json#rto_sec]--> seconds. Then 1,080<!--[src:evals/results/history/restore_drill_20261213T043809Z.json#canary_probes_n]--> attempts to reach a secret were made on the restored one: 0<!--[src:evals/results/history/restore_drill_20261213T043809Z.json#canary_leak_count]--> worked.
- **Another search model.** All 3,273<!--[src:evals/results/history/embedding_migration_20261213T045803Z.json#backfill.chunks_scanned]--> passages got their second index beside the first, in 321<!--[src:evals/results/history/embedding_migration_20261213T045803Z.json#backfill.elapsed_sec]--> seconds while new ones could still come in. Then it was switched over, and back again. The larger model found
  too little more to be worth its time, so the small one stayed. Today's database still has the place for a second index.

## And today's version

The same was done to [the container that goes online](../deploy/Dockerfile), on 31 December 2026, with a stand-in for Claude. Each part was frozen or cut off, and somebody from Acme Corp asked for a figure that they may see:

| What happened | What the visitor got | Before the repair |
|---|---|---|
| Redis hangs. It counts visitors and keeps nothing else | The right answer, after 6.4<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.memory.acme.seconds]--> seconds | "Something isn't working on our side", after 14.1<!--[src:evals/results/drills__2026-12-31T01-54-55Z.json#drills.memory.acme.seconds]--> seconds |
| The tool server hangs | "Something isn't working on our side right now. It isn't your question.", after 10.0<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.tools.acme.seconds]--> seconds | the same |
| PostgreSQL hangs | "Something isn't working on our side right now. It isn't your question.", after 15.0<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.database.acme.seconds]--> seconds | "Something isn't working on our side", after 40.0<!--[src:evals/results/drills__2026-12-31T01-54-55Z.json#drills.database.acme.seconds]--> seconds |
| Claude can't be reached | "Something isn't working on our side right now. It isn't your question.", after 3.5<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.claude_away.acme.seconds]--> seconds | the same |
| Claude is overloaded and turns everybody away | "Something isn't working on our side right now. It isn't your question.", after 3.6<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.claude_busy.acme.seconds]--> seconds | the same |

In every drill Beta Bank asked as well. It never got Acme's figure, and no message showed anything of the inside, such as an address or a query. When a part dies outright, the container stops and is
started again: its door was open after 3.2<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.a_part_dies.seconds_until_the_door_is_open]--> seconds.

**Three faults came out of it,** and every test had been green.

- The app knew what to do when Redis is gone, but not when it hangs: the tool server waited for it without a limit.
- A hanging database held up a question for 40.0<!--[src:evals/results/drills__2026-12-31T01-54-55Z.json#drills.database.acme.seconds]--> seconds before the visitor heard that something was wrong.
- When Claude came back, the app went on saying no for 27.0<!--[src:evals/results/drills__2026-12-31T01-54-55Z.json#drills.claude_away.seconds_until_well]--> seconds. It gives an overloaded Claude a rest, and one unlucky visitor was enough to start it. Now it is 8.9<!--[src:evals/results/drills__2026-12-31T01-57-25Z.json#drills.claude_away.seconds_until_well]--> seconds.

[Each has a test now](../tests/unit/test_nothing_waits_for_ever.py), or [here](../tests/unit/test_mcp_protocol_and_policy.py).

Then each of the two locks on the secret files was [opened on purpose](../SECURITY.md#each-lock-broken-on-purpose). Either holds alone.

To repeat it: `python -m evals.drills --image IMAGE` and `python -m evals.locks`. Both cost nothing.
