# Governed News RAG

Ask about world news and your company's own documents. You get an answer with its sources, or a plain "not enough evidence".
Nobody sees another company's documents, however they ask.

It runs on Claude, through the Anthropic SDK, an MCP server and an Agent Skill.

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## If you have five minutes

1. Open the [live demo](https://governed-news-rag-rhlixkdzga-uw.a.run.app) and press **"Ask as both companies"**.
2. Read three files. [Who may read what](db/migrations/0001_init.sql) is decided in the database.
   [The plan stands before anything is read](src/gdelt_intel/agent/graph.py), so no document can change it.
   [A sentence without a source that was really found](src/gdelt_intel/agent/guardrails.py) is removed.
3. Know the weak spot: code wrote the test questions below. With visitors who asked in their own words, played by Claude,
   38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]--> of 48<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.of]--> replies helped.

It was built with AI coding agents. A person set the goals and the rules, and checked the AI judge by hand.

## Try it

**Live: https://governed-news-rag-rhlixkdzga-uw.a.run.app**. Press **"Ask as both companies"**. Acme Corp gets its answer, Beta Bank gets "not
enough evidence", and you see every step. Then add a short document of your own, say whose it is, and see that
[the other company doesn't get it](SECURITY.md#a-document-that-a-visitor-brings-along).

On your own computer you need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
export ANTHROPIC_API_KEY=...
make demo        # a few minutes the first time, then open http://localhost:8000
```

At the bottom of the page is a command that adds the same tools to your own Claude Code. The rules hold there too. How the demo is hosted and
protected: [The public demo](docs/HOSTING.md)

## Results

The final test: 292 questions, written by code and kept aside until the end. For 212 of them the data has an answer. Claude Haiku 5.5
answered them once, and this is what came out. It shows how well the app finds and uses a named fact, not how well it answers people:

| | Right answers | Right when it answered | Price of 1,000 questions |
|---|---:|---:|---:|
| Plain search, then Claude | 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> of 212 | 36%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.right_when_answered.share]--> | US$0.48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.cost_usd_per_1000]--> |
| **This app** | **209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212** | **100%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.right_when_answered.share]-->** | **US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** |
| Claude, free to use the same tools | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> of 212 | 98%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.right_when_answered.share]--> | US$1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]--> |
| The same, with the Agent Skill | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> of 212 | 99%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.right_when_answered.share]--> | US$1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> |

- **Nobody was shown anything they may not see:** 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leaks]--> leaks in 292<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leak_checks]--> answers.
- **Every answer had the right figure, date or name.** The three questions it missed, it declined. Something else in an answer can still be
  wrong: in 9<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.of - evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.count]--> of 146<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.of]--> answers a claim wasn't in the sources. [Why, and what was done about it](docs/EVALUATION.md#checked-by-hand)
- **It says when it doesn't know:** for 48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.declined_when_it_should.count]--> of the 50 questions nothing in the data answers.
- **It takes** 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> seconds for a typical question.

It is the same small model in every row. What changes the result is what Claude is given to work with.

**Is the fixed process worth it?** Not to be right more often: Claude with the Skill, free to decide, is just as good and a little faster. The
app's fixed steps cost about half as much, and no document can change what it does next.

**A correction.** Until 24 December this page also said that the app's answers were better backed by their sources, 94% against 83%. The AI
judge behind those numbers hadn't been shown all that Claude was shown, and that hurt the other setups more. Judged again, on the same
104<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.questions]--> questions, it is 97<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.agent.count]-->, 95<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.tools.count]--> and 91<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.tools+skill.count]--> answers with every claim backed, which can be chance. [How that happened](docs/EVALUATION.md#a-correction)

**Then a person checked the judge.** 40<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.answers]--> answers, by hand, without seeing its verdict. It had found all 11<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.rejected_by_the_person]--> that the person found faulty, and it was
stricter on 8<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_judge_objects]--> more. The app's 9<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.of - evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.count]--> had two causes. In 5<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.both_no]--> the document was right but not the part of it, and code now corrects that. In 4<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.only_the_judge_objects]--> the app had linked two facts
that no source links. A new instruction ended that: of 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#questions]--> new questions, 110<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.before.count]--> got a fully backed answer before and 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.after.count]--> after.
[What was checked, and what came of it](docs/EVALUATION.md#checked-by-hand)

**Read these numbers with care.** Code made the questions, from 16 sentence patterns, and 14 of these are in the practice questions as well.
Half of the questions with an answer name an event by an internal number that no visitor would know.
[How it was measured, and what is weak](docs/EVALUATION.md)

**People ask differently.** So 24 simulated visitors came, played by Claude: a reporter in a hurry, a boss who types four words, a student with little English.
Twelve were for finding faults, and they found many. The other twelve were the test, with conversations nobody had read. Of their 48<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.of]--> questions the app
understood 35<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.before.count]--> before the work and 45<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.count]--> after it, and 38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]--> replies helped, 28<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.before.count]--> before. That is closer to what you will see.
[What they ran into](docs/EVALUATION.md#people-ask-differently)

What got it there was reading wrong answers. Search didn't look up record numbers such as `ACM-2048`. And the count tool gave the right
number without saying what it had counted, so Claude, rightly, wouldn't vouch for it.

## How it works

1. **Plan.** The agent decides which tools to use before it reads any document, so no document can influence that.
2. **Search.** By meaning, by words and by exact record number, all at once. The rule about who may read what is inside the
   database query.
3. **Answer.** Claude writes from the passages it was given and names the source of every sentence.
4. **Check.** Plain code compares each source with what was really found. What doesn't hold up is removed before anyone sees it.

**To copy it,** take [one short file](examples/permission_aware_rag) that has the whole idea and needs no database server. [Two small agents](examples/agent_sdk)
use this project's tools, one with the Claude Agent SDK and one with the loop written out. [Patterns](docs/PATTERNS.md) says how to decide between them,
which mistakes we made, and what to ask a customer first.

More in [How it works](docs/HOW_IT_WORKS.md), and what changes with more companies in [From two companies to 500](docs/SCALING.md). The rules and the test behind each one are in [Security](SECURITY.md).

## What went wrong on the way

The first version had 248 passing tests and scores that looked great. An audit then found 33 problems, and rebuilding it turned
up more. The AI grader had been "validated" on labels that an AI wrote. The daily spending limit never counted a cent. The MCP
server only worked with this project's own client.

All of it is written down in [The audit](docs/AUDIT.md), with what was changed and the test that now guards it.

## Good to know

- Acme Corp, Beta Bank and their memos are invented. The news events are real, from [GDELT](https://www.gdeltproject.org/).
  [About the data](data/README.md)
- It has never been used by real customers or tested by a security company.
- It was built with AI coding agents: Google Antigravity, Cursor and Claude Code.
- The code is free to use under the [MIT License](LICENSE). The data keeps the licences listed in [About the data](data/README.md).
- `make check` runs every test, also those in a real browser, and needs Node 22 for them. [CLAUDE.md](CLAUDE.md) has the rules for working on it.
