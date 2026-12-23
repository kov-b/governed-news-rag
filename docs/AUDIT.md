# The audit: 33 problems in the first version, 13 more in the second, and 13 on the way online

The first version of this project looked finished. It had 248 passing tests, clean types and good-looking scores. Then it was
audited line by line, with the help of an AI agent, and the scores were worked out again from the raw answers. The audit found 33 problems. Rebuilding the
project for this repository turned up 13 more.

This page is here because the mistakes are more useful than the successes. Most of them would fool any team: the code was fine,
but the evidence wasn't.

## The ones that mattered most

**The AI grader was "validated" against itself.** The labels it was checked against were called human, but an AI agent had
written them. 48 of the 50 held-out examples were copies of the tuning examples, and all 50 wrong answers contained the same
made-up sentence. A perfect score on that says nothing. *Now:* code checks the answer wherever there is one right value, and the
labels say who made them.

**Production didn't run what was measured.** Every score came from a setup with a reranking model. The app never loaded it.
*Now:* the evaluation starts the real app and changes nothing that affects answers.

**"Live" was frozen in time.** "The last 48 hours" always meant two days in December 2026, because a test date had been left in
the code. *Now:* the app asks a clock, and a test fails if a date appears in the source.

**The load test measured the cache.** "50 users at once" was one small set of questions, all answered from memory. The claim was
withdrawn.

**Perfect refusals hid a worse problem.** The system declined every question it should decline. It also declined
39%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]--> of the questions it could have
answered. *Now:* the two numbers always stand next to each other.

## What the second look found

These were still there after the 33 were fixed. Each has a test now.

| Problem | Why it mattered |
|---|---|
| Search didn't look up record numbers. `ACM-2048` was treated as two ordinary words. | The main reason answers were missing. See [the evaluation](EVALUATION.md). |
| The MCP server replied in a format of its own, which only this project's client understood. | No other client could use it, Claude Code included. The official client now runs as a test. |
| The search tool sent only the first 400 characters of a passage. | The sentence that mattered was often further down. |
| The leak check compared answers with the secrets of an older set of documents. | It could not have found a leaked secret. |
| The daily spending limit never counted any spending. | A public demo could have run up a bill. |
| Two questions that differ only in a number could share a stored answer. | "What does ACM-2048 say?" could return ACM-2046. |
| "Eval on your data", the report for new customers, made up its accuracy figures. | It is now a real check on their own questions. |
| 590 review labels said "human" with nothing to show that a person had done it. | They now say "agent", and "human" is kept for reviews a person really made. |
| 16 questions named an ID that readers can't see. | The right reply was "I can't find that", and it was marked wrong. |
| "Found in the first 20" was a copy of "found in the first 5". | A number nobody had measured. |
| Cost was guessed from an assumed split of tokens. | It is now counted per call. |
| Follow-up questions were asked without the conversation before them. | They didn't test what their name said. |
| Totals of events covered only the rows that were shown. | Long periods were undercounted. |

## What going public brought to light

On one's own computer nobody attacks. Before the demo went online it was attacked on purpose, and used by a crowd of 30 imitated
visitors. Each of these was shown to be real first and has a test now.

| Problem | How it was found | Now |
|---|---|---|
| Anyone could write a made-up address into a header and get a new allowance each time. | Eight questions from eight made-up addresses, with a limit of three. All eight were answered. | Only the address our own proxy saw counts. |
| A visitor over their own limit still used up everybody's day. | Three answered, eight counted. | A visitor's own limit is checked first. |
| A question broken off halfway was never counted. | Hung up while Claude was writing, then looked at the counter: nothing. | It is counted before Claude is asked, and corrected afterwards. |
| Refused questions still wrote to the database. | Counted the rows. | Nothing is written before the last check. |
| Someone who left just before the first byte kept their place for good. A few of them, and nobody could ask any more. | Hanging up at random didn't show it. Calling the code at that exact moment did. | The place is given back however the reply ends. |
| Six questions at once needed more than 2 GB, and the whole container was stopped. | Sixteen questions at the same moment. | One ranking at a time, in small portions that give their memory back. On 880 passages every score is the same as before. The worst crowd we tried now needs half of the 2 GB. |
| The first question after a start failed, because loading everything took longer than a search may take. | The first two of twelve test questions got no answer, the same two worked a minute later. | It opens its door after a first search of its own. |
| "Last week" was ignored without a word, and the answer came from any week. | Asked what strangers ask, not what the test asks. | Weeks, months and weekdays are understood, and Claude is told what day it is. For the 442 questions of the evaluation nothing changes, and [a test](../tests/unit/test_query_parser.py) makes sure of it. |
| The container could reach nobody, so online every question was declined. | The check from outside, on the first deployment. At home a stand-in answered instead of Claude, over a connection without encryption. | The slim image has a list of certificate authorities, and GitHub opens that connection after every change. The page also says when a fault is ours, and no longer calls it "not enough evidence". |
| "Between 20 and 26 November" was read as the 26th alone, so the count of a week was that of a day. | Asked the live demo one of its own examples in other words. | Ranges of named dates are read as such, and [a test](../tests/unit/test_query_parser.py) goes through the ways to say them. |
| With eight questions at once, Google turned visitors away. | Sent strangers' questions to the real address, eight at a time. Google sends nobody to a container whose processor is busy, and ranking keeps ours busy. | Google may add two containers, and each accepts the others' badges. A ranking that was done once isn't done again. The page waits and asks again, and a question that found no room doesn't count. |
| A singer's wedding photo came up as news from Japan. | Asked what strangers ask first: "What happened in Japan last week?" GDELT often gets the place wrong. Of the demo's 3,000 headlines, 1,309 didn't bear theirs out. | The demo takes stories whose headline fits the place. The evaluation still runs on everything. |
| The search models' library reported its use to its maker. | The build machine's firewall refused a connection nobody had asked for. | Switched off. |

## The 33, in short

| Area | Findings | Example |
|---|---|---|
| Evidence | A5, A9, N2 to N7, N9, N10, N13 | Labels, near-identical test documents, questions with several right answers, claims never tested |
| Access and privacy | A1, A2, N14 to N19 | A colleague could open your conversation; removing one customer could delete another's; error messages showed internals |
| Answer quality | A3, A4, N1, N8, N11, N12 | The second half of a two-part question was dropped before ranking |
| Running it | N20 to N24 | A new database connection for every request; a counter that never counted |
| Cloud setup | A6 to A8 | A scheduled job called a command that didn't exist. That setup isn't part of this repository |

The tests carry the finding's number, for example `test_aud_n18_retention_preserves_thread_with_recent_checkpoint`. They are in
[`tests/unit/test_audit_regressions.py`](../tests/unit/test_audit_regressions.py) and
[`tests/integration/test_audit_regressions_db.py`](../tests/integration/test_audit_regressions_db.py).

## Accepted for now

Two libraries have known holes and no fixed version yet. `orjson` comes with LangGraph and never sees outside input here.
`Pillow` comes with the search models, and no image is ever opened. Both are listed in
[the automatic checks](../.github/workflows/ci.yml), to be looked at again by 21 January 2027.
