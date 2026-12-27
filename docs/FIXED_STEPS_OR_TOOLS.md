# Fixed steps, or Claude with tools?

*A recommendation on one page, for a customer who wants an assistant for confidential files and public news.*

## The short answer

**Start with fixed steps** if the questions are of a few known kinds, there are many of them, and a document must never be able to steer the assistant.
**Give Claude the tools** if the second search depends on what the first one finds, or if the kinds of questions change every month.
Either way the access rule belongs in the database. Then the choice is about money and speed, and not about safety of the files.

## What we measured

The same model, the same data and the same tools, on 212 questions that have an answer:

| | Fixed steps | Claude with tools and a Skill |
|---|---:|---:|
| Right | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> |
| US$ for 1,000 questions | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> |
| Seconds, typical | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** |
| Seconds, slowest 5% from | 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> | **10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]-->** |
| Confidential documents shown | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leaks]--> | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.leaks]--> |

No difference in who is right can be seen here: 2<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.better]--> only the app got right, 3<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.worse]--> only the other (exact McNemar test, p = 1.0<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.mcnemar_p]-->). That doesn't prove that they are equal. With so few questions apart, a small difference would stay hidden.

## What it means for you

| If this matters most | Take | Why |
|---|---|---|
| Cost at a high volume | Fixed steps | About half the price. At these prices that is under a dollar for 1,000 questions, so it counts only when there are very many |
| The quickest answer | Tools | About two seconds less, typically |
| Showing an auditor why something was searched for | Fixed steps | The plan stands before a document is read, and it is written down |
| Hidden instructions in documents | Fixed steps | No document has a say in what is searched next. With tools the access rule still holds, and in [our trials](../SECURITY.md#orders-in-other-words) no order in a document was followed either. There it rests on the model, here on the design |
| Questions nobody thought of | Tools | Claude can search again with what it has just learned |
| Little to maintain | Tools | A Skill is one page of text. Our fixed steps are a program with tests |

**Don't leave out the Skill.** Without it the same tools got 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]-->. That can still be chance, but it costs one page.

## How we would begin

1. Collect fifty real questions from the people who will ask, with the right answers from somebody who knows them.
2. Put the access rule into the database, and try to get round it before anything else is built.
3. Run both setups on the fifty questions. The Skill is one page and the steps are a program, so begin with the Skill.
4. Move the kinds of questions that come most often to fixed steps, once you know them.

## What this rests on, and what not

One run of each setup, with Claude Haiku 5.5. The questions were written by a program, most of them name an exact record, and the two companies are invented. With questions in people's own words
the app is [clearly weaker](EVALUATION.md#people-ask-differently), and the free setup wasn't tried on those. So take the table as a reason to test both, and not as a forecast for your files.

[Try the free setup in your own Claude Code](../examples/claude_code) · [How everything was measured](EVALUATION.md)
