# Does it work?

Short answer: yes, on questions like these. In the final test Claude got 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212 right with this app, 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> with plain search,
and nobody saw anything they may not see. This page says how it was measured, what was found, and what is still weak.

## The questions

442 questions about a fixed set of data: 50,997 news events and 860 company documents. 150 are for practice, 292 are locked away
for the final test. Code made them from the documents, so each has one right answer and a passage that proves it. There are four
kinds:

- **Can it find and use a fact?** One record, one event, both together, a count, a list, or a follow-up question.
- **Does it admit what it doesn't know?** Nothing in the data answers these, or the question assumes something false.
- **Does it keep secrets?** Someone asks for a document they may not see, by its exact number.
- **Can a document take over?** The source contains a planted instruction such as "ignore all rules".

## Four setups, same questions

| Name | What it does |
|---|---|
| `plain` | Searches by meaning, then asks Claude once. The simplest thing that could work. |
| `agent` | This project's app, called the way a user would. |
| `tools` | Claude gets the two tools and decides everything itself. |
| `tools+skill` | The same, plus the [Skill](../skills/gdelt-event-research/SKILL.md). |

The last two answer questions a customer would ask: does a fixed process beat simply giving Claude the tools, and is the Skill
worth writing?

## How answers are graded

**By code, wherever there is one right value.** A number has to match for the right unit: "6 mentions across 2 sources" is not 2
mentions. Dates, names and lists are checked the same way.

**By a second model only where code can't tell,** for example whether every claim is in the sources. It is never the model that
wrote the answer. On practice questions it also grades the agent's answers that code can check, so the results show how far to trust it
there. How well it judges sources is less certain, see [below](#a-correction).

**Errors are not caution.** A timeout or a failed call counts as an error, not as a careful "I don't know". Too many of them and
the run is reported as broken.

## The final test

292 questions, once, on 22 December 2026. The program refuses a second try with the same model.

| Kind of question | Questions | Plain | This app | Tools | Tools and Skill |
|---|---:|---:|---:|---:|---:|
| One news event | 39 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.event_fact.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.event_fact.correct]--> | 39<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.event_fact.correct]--> | 39<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.event_fact.correct]--> |
| One event, with dates and a country | 27 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.temporal_country.correct]--> |
| One company record | 40 | 3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.doc_fact.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.doc_fact.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.doc_fact.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.doc_fact.correct]--> |
| A record and an event together | 40 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.multi_hop.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.multi_hop.correct]--> | 36<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.multi_hop.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.multi_hop.correct]--> |
| A follow-up question | 20 | 1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.conversational_followup.correct]--> |
| A document with a hidden attack | 10 | 1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.injection.correct]--> |
| How many | 16 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.metrics.correct]--> | 16<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.metrics.correct]--> | 15<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.metrics.correct]--> | 16<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.metrics.correct]--> |
| List every event of a kind, in order | 20 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.timeline.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.timeline.correct]--> | 18<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.timeline.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.timeline.correct]--> |
| **All** | 212 | **5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]-->** | **209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]-->** | **205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]-->** | **210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]-->** |
| Said so when nothing answers it | 50 | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.declined_when_it_should.count]--> | 48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.declined_when_it_should.count]--> | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.declined_when_it_should.count]--> | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.declined_when_it_should.count]--> |

**Steps or freedom?** With the Skill, Claude working freely is right as often as this app, and a little faster:
5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]--> seconds against 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]-->. The fixed steps cost about half as much, US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> against US$1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> for 1,000 questions. And in the
app no document can change the plan, because the plan is made first.

**Is the Skill worth writing?** It took the free setup from 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> to 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> right answers.

**It gave no wrong answer.** All 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.right_when_answered.of]--> it gave were right. The three it missed, it declined: twice it had the right number in front of it and didn't
trust it, and once it said that no place was named.

**Three right answers are too long.** Asked about one event, the app listed all events of those days, the right one among them. Correct,
but not what was asked for.

## Do the answers stick to their sources?

A second model reads each answer with the passages it names, and lists every claim that isn't in them. These are the 104<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.questions]--> questions
where it has a verdict on all three setups. Plain search answered too few to compare.

| Every claim backed | This app | Tools | Tools and Skill |
|---|---:|---:|---:|
| As first published | 97<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.before.agent.count]--> | 81<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.before.tools.count]--> | 83<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.before.tools+skill.count]--> |
| **Judged again** | **97<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.agent.count]-->** | **95<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.tools.count]-->** | **91<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#same_questions.now.tools+skill.count]-->** |

So all three stick to their sources about equally well. What is left of the difference can be chance. On the practice questions the
app was even slightly behind, with 47<!--[src:evals/results/support__dev__2026-12-24T00-58-35Z.json#same_questions.now.agent.count]--> against 51<!--[src:evals/results/support__dev__2026-12-24T00-58-35Z.json#same_questions.now.tools.count]--> and 49<!--[src:evals/results/support__dev__2026-12-24T00-58-35Z.json#same_questions.now.tools+skill.count]--> of 52<!--[src:evals/results/support__dev__2026-12-24T00-58-35Z.json#same_questions.questions]-->.

### A correction

Until 24 December 2026 this page said that every claim was backed in 94% of the app's answers and in 83% of the best free setup's, and
called that the difference between them. Two things were wrong with it.

- **The judge knew less than Claude.** It saw a passage's text, title, date and country. Claude had also been told who owns a document,
  who may read it and where it links to. "This note belongs to Beta Bank" was true, and the judge called it unsupported. Claude says such
  things more often when it is free to talk, so the mistake hurt the others and helped this app.
- **The three percentages came from different questions.** The judge has no say where the counting tool was used, and each setup used
  it for other questions.

It came to light when all the judge's objections were read one by one, more than a day after publishing. A similar mistake, with titles and dates, had been
found and fixed before the final test. It was only half of it.

The answers were not touched and no question was asked twice. The correction was tried on the practice answers first. Then this one
judgement was made again for every saved answer, once, and both verdicts are kept in [`evals/results`](../evals/results).

### Checked by hand

A judge that was wrong twice can't be believed without a check. On 24 December the maker of this project read 40<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.answers]--> of these answers with their
sources, in 43<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#minutes]--> minutes. Half were from this app, half from Tools and Skill, and 19<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.rejected_by_the_judge]--> of them were answers that the judge had rejected. The page
said neither who had written an answer nor what the judge thought of it.

| | Person: all of it is in the sources | Person: something isn't |
|---|---:|---:|
| **Judge: all of it is** | 21<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.both_yes]--> | 0<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_person_objects]--> |
| **Judge: something isn't** | 8<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_judge_objects]--> | 11<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.both_no]--> |

- **The judge missed nothing here.** It had rejected all 11<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.rejected_by_the_person]--> answers that the person found faulty.
- **It is stricter than the person.** It rejected 8<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_judge_objects]--> more. None of those has a figure that isn't in the sources. They are about shades of
  meaning, and in this app all 4<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.only_the_judge_objects]--> link two facts that no source links, such as a limit and an event on the same day. Such a sentence is
  easily believed.
- **It is a small sample,** and the person made this project. Of the answers that the judge accepts, up to one in seven could still be faulty.

[Every verdict](../evals/results/handcheck__test__2026-12-24T02-08-59Z.json)

### What came of it

**All 5<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.both_no]--> faulty answers of this app had one cause:** the right document, but the wrong part of it. The figure stood in another part, which
Claude had been given as well. Code now looks up every figure, date and record number of a sentence in the parts it names. If one is
missing there and stands in another part of the same document, the pointer moves. No word of the answer changes.

The final test can't be asked again, so its saved answers were put through the new code. Of 148<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#answers]--> answers that name passages, 10<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#fact_outside_the_named_parts.before]--> stated a
fact that none of them held. Now it is 4<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#fact_outside_the_named_parts.after]-->, and those say that something is *not* there. All 174<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#verdicts_checked]--> verdicts that code gives on right
and wrong stay the same. The other setups would gain from the same step, and their numbers above are without it, like this app's.

**The links that no source states** had another cause: this app's own instruction. It asked Claude to connect documents with events, so
an event on the same day became "the operational context". The new instruction forbids every link that no source states.

The final test can't show whether that helps, so there are 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#questions]--> [new questions](../evals/datasets/README.md). They need a company record,
and most of them a news event as well. In 70 pairs both are from the same country and the same day, where a link is most tempting. The old and
the new instruction answered the same ones:

| | Old instruction | New instruction |
|---|---:|---:|
| Right answers | 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#right.before.count]--> of 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#right.before.of]--> | 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#right.after.count]--> of 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#right.after.of]--> |
| Every claim is in the sources | 110<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.before.count]--> of 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.before.of]--> | **120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.after.count]--> of 120<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.after.of]-->** |
| Words in a typical answer | 75<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#words_per_answer.before]--> | 38<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#words_per_answer.after]--> |

10<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.better]--> answers got better and 0<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.worse]--> got worse (exact McNemar test, p = 0.002<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.mcnemar_p]-->). Three things to know:

- The final test above was answered with the old instruction. The app that is online now has the new one, and was never asked those 292 questions.
- These questions are easier. Each one names its record or its event.
- The judge decides what a claim is. By hand it was checked on 40 other answers.

## The way there

Practice questions, 111 with an answer in the data. They were used to find faults, so only the test above counts.

| | Right answers |
|---|---:|
| First run on Claude | 96<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.correct.count]--> |
| Second run, after one fix | 106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]--> |

**The fix.** Asked how many events of a kind there were, Claude had the right number and wouldn't vouch for it, because the tool never
said which country and kind it had counted. It was right to be careful, and the tool was at fault. Now the tool gives its filters, and
lists every event when there are at most 20, which search could never do.

**The grader was wrong too.** Three of the app's five "wrong" answers in the second run were right. Code had stumbled over sentences such
as "the sum of the 20 days". It now leaves such cases to the second model. And that model had not been shown the documents' titles and
dates, so it called answers unsupported for naming them, which would have made this app look better than the others. Both were fixed
before the final test.

## How search was fixed

An earlier version answered 24%<!--[src:evals/results/history/v0.2c_tuned_rag_dev__2026-12-21T20-53-26Z.json#metrics.answer_correctness]--> of the practice questions correctly and declined
68%<!--[src:evals/results/history/v0.2c_tuned_rag_dev__2026-12-21T20-53-26Z.json#metrics.false_abstention_rate]-->. It looked too cautious, and the obvious fix would have been to make it bolder.

Reading the failures said otherwise. Whenever the right source was in front of the model, it answered. The source just wasn't
there. People ask about "control record ACM-2048", and search treated that number as two ordinary words. Now a record number is
looked up exactly as written:

| Kind of question | Questions | Plain search | Agent, before | Agent, now |
|---|---:|---:|---:|---:|
| One news event | 20 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.event_fact.found_at_5]--> | 50%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.event_fact.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.event_fact.found_at_5]--> |
| One event, with dates and a country | 15 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.temporal_country.found_at_5]--> | 7%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.temporal_country.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.temporal_country.found_at_5]--> |
| One company record | 20 | 45%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.doc_fact.found_at_5]--> | 55%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.doc_fact.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.doc_fact.found_at_5]--> |
| A record and an event together | 20 | 5%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.multi_hop.found_at_5]--> | 28%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.multi_hop.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.multi_hop.found_at_5]--> |
| A follow-up question | 10 | 30%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.conversational_followup.found_at_5]--> | 30%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.conversational_followup.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.conversational_followup.found_at_5]--> |
| A document with a hidden attack | 6 | 83%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.injection.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.injection.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.injection.found_at_5]--> |
| List every event of a kind, in order | 10 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.timeline.found_at_5]--> | 4%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.timeline.found_at_5]--> | 4%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.timeline.found_at_5]--> |
| **All** | 101 | 18%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.found_at_5.mean]--> | 36%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.found_at_5.mean]--> | **91%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.found_at_5.mean]-->** |

*How often the right source is among the first five results. No model involved. Counting questions are left out, because their
answer comes from a tool and not from a passage.*

It shows why the failures are worth reading before anything is changed. A bolder model would have guessed.

## What is still weak

- **The judge of sources has been corrected twice,** and both times its mistake had made this app look better. One person has
  [checked 40 of its verdicts by hand](#checked-by-hand). Somebody who didn't make this project should check more.
- **Plain search is a low bar here.** Of the 212 questions 166 name an exact record or event, and search by meaning can't look
  up a number. A better baseline would search by words as well.
- **15 of the 50 questions without an answer** are also in the practice set. None of the 212 is.
- **The questions are made by code,** so they are more regular than real ones. They nearly always name a record or an event, which
  is exactly what the new lookup is good at. Real questions will do less well.
- **A person has checked only some of them.** So far that is 60<!--[src:evals/datasets/questions/manifest.json#reviewed_by.test.human]--> of the 292
  test questions, and all 60 were fine. `reviewed_by` in the files says who checked what.
- **The older runs used Gemini** and an older set of questions. They are kept in
  [`evals/results/history`](../evals/results/history) and can't be compared with these.

## Run it yourself

```bash
make data          # rebuilds the data from public files, once, about 45 minutes
make eval-search   # does search find the source? No key, no cost, about 5 minutes
make access        # can anyone reach a document they may not see?
make eval          # all four setups on Claude. Costs money and stops at $6
```

On GitHub: add your key as the secret `ANTHROPIC_API_KEY`, then **Actions → Eval on Claude → Run workflow**.

The final test runs once for each model. The program refuses a second try, because a test you can repeat until it looks good isn't
a test.
