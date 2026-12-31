# Fixed steps, or Claude with tools?

*A recommendation on one page, for a customer who wants an assistant for confidential files and public news.*

## The short answer

**Start with Claude and the tools** if people will ask in their own words. In our trial it helped much more often. **Take fixed steps** for questions of a few known kinds, by record or by date, when there are very many of them, or when it must be certain
by design that no document can change what is searched for.
Either way the access rule belongs in the database. Neither setup showed anybody a file that wasn't theirs, so the choice is about usefulness, money and proof, and not about who may read what.

*Until 27 December this page recommended fixed steps to begin with. Then both were asked questions in people's own words for the first time, and that changed it.*

## What we measured

| | Fixed steps | Claude with tools and a Skill |
|---|---:|---:|
| **In people's own words:** replies that helped, of 48<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.questions]--> | 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]--> | **45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->** |
| US$ for 1,000 of these | **1.61<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.cost_usd_per_1000]-->** | 2.55<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.cost_usd_per_1000]--> |
| Seconds, typical, and slowest 5% from | 9.0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.seconds.p50]--> and 15.7<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.seconds.p95]--> | **6.0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.seconds.p50]-->** and **11.3<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.seconds.p95]-->** |
| **By record, event or date:** right, of 212 | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> |
| US$ for 1,000 of these | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> |
| Seconds, typical, and slowest 5% from | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> and 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** and **10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]-->** |
| Confidential documents shown, in both | 0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.leaks]--> | 0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.leaks]--> |

On questions by record no difference in who is right can be seen: 2<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.better]--> only the app got right, 3<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.worse]--> only the other. That doesn't prove that they are equal.

## What it means for you

| If this matters most | Take | Why |
|---|---|---|
| People who ask as they talk | Tools | They ask for things that aren't a search, lean on the last answer and are vague. Claude copes with that, and our fixed steps don't |
| The quickest answer | Tools | Two to three seconds less, typically |
| Little to maintain | Tools | A Skill is one page of text. Our fixed steps are a program with tests |
| Cost at a high volume | Fixed steps | About half to two thirds of the price. At these prices that is about a dollar for 1,000 questions, so it counts only when there are very many |
| Showing an auditor why something was searched for | Fixed steps | The plan stands before a document is read, and it is written down |
| Hidden instructions in documents | Fixed steps | No document has a say in what is searched next. With tools the access rule still holds, and in [our trials](../SECURITY.md#orders-in-other-words) no order in a document was followed either. There it rests on the model, here on the design |
| Every sentence with a source that holds | Fixed steps, for now | Code takes out what has none. In the trial everything was backed in 13<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.every_claim_backed.count]--> of 20<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.every_claim_backed.of]--> answers, against 6<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.every_claim_backed.count]--> of 19<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.every_claim_backed.of]-->. That can be chance, and nothing keeps you from putting the same check behind the free setup. We haven't tried that |

**Don't leave out the Skill.** Without it the same tools got 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> of the 212. That can still be chance, but it costs one page.

## How we would begin

1. Collect fifty real questions from the people who will ask, with the right answers from somebody who knows them.
2. Put the access rule into the database, and try to get round it before anything else is built.
3. Run both setups on the fifty questions. The Skill is one page and the steps are a program, so begin with the Skill.
4. Move the kinds of questions that come most often to fixed steps, once you know them.

## Can you have both?

**Yes, and it is what we would build today.** Records, counts and complete lists go to the fixed steps. Everything else goes to Claude and the tools, and code looks for the quote behind each of its sentences. On 31 December twelve new invented people asked all of them the same questions:

| 48 questions in people's own words | Fixed steps | **Both, in two lanes** | Claude with tools and a Skill |
|---|---:|---:|---:|
| Replies that helped | 21<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.helped.count]--> | **43<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.count]-->** | 42<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.helped.count]--> |
| Everything backed by its source | 9<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.every_claim_backed.count]--> of 16<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.every_claim_backed.of]--> | **29<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.count]--> of 38<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.of]-->** | 6<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.count]--> of 13<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.of]--> |
| US$ for 1,000 of these | **1.56<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.cost_usd_per_1000]-->** | 2.97<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.cost_usd_per_1000]--> | 3.24<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.cost_usd_per_1000]--> |

**What you give up:** in the free lane a document that was read has a say again in what is searched next. The access rule holds as before, and in [our trial](EVALUATION.md#two-lanes) no hidden order was followed. But there it rests on the model, and in the fixed steps on the design. Whoever can't accept that leaves the lane off:
it is one setting.

We also tried a planner that searches freely but never sees a word of a document. It helped with 35<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.helped.count]--> of 45<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.helped.of]-->, for four times the price of the fixed steps. [If no document may ever steer a search](EVALUATION.md#a-planner-that-never-reads) and people ask freely, it is the design to go on with.

## What this rests on, and what not

One run of each, with Claude Haiku 5.5. No real person has asked either of them. The people were invented by a model and the replies judged by another. The project's owner read half of them and [found the same order and fewer helpful replies](EVALUATION.md#and-what-does-a-person-say), 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.count]--> of 20<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.of]--> against 16<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.count]--> of 22<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.of]-->. The two companies are invented too. [What was unfair in it](EVALUATION.md#the-same-people-ask-both-setups)
hurt the setup that won. So take the tables as a reason to test both with your own people, and not as a forecast.

[Try the free setup in your own Claude Code](../examples/claude_code) · [How everything was measured](EVALUATION.md)
