# Does it work?

Short answer: very well on questions that name what they are about, and only half the time on questions as people ask them. There [Claude with the same tools and no fixed steps](#the-same-people-ask-both-setups) does much better. In the final test Claude got 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.of]-->
right with this app, 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> with plain search. When [simulated visitors asked in their own words](#people-ask-differently), 38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]--> of 48<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.of]--> replies helped. Nobody saw anything they may
not see. This page says how it was measured, what was found, and what is still weak.

The final test was taken by the version of 22 December. The app has changed since, mostly in how it reads a question and words an answer.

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

### With and without a number

166<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.with_a_number.of]--> of the 212 questions name a record or an event by its exact number, and search by meaning can't look one up. So here are both kinds apart, counted from the same saved answers:

| Right answers | 166<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.with_a_number.of]--> questions with a number | 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.of]--> without |
|---|---:|---:|
| This app | 163<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.with_a_number.count]--> | 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.count]--> |
| Claude with the tools and the Skill | 164<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.tools+skill.with_a_number.count]--> | 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.tools+skill.without.count]--> |
| Claude with the tools | 162<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.tools.with_a_number.count]--> | 43<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.tools.without.count]--> |
| Plain search | 4<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.plain.with_a_number.count]--> | 1<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.plain.without.count]--> |

The questions without a number still come from sentence patterns: 20 ask for all events of a kind, 16 for a count, and 10 are about a document with a hidden attack. How people ask is [another matter](#people-ask-differently).

**Is the Skill worth writing?** With it the free setup got 210<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.after.count]--> right answers, without it 205<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.before.count]-->: 7<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.better]--> better and 2<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.worse]--> worse. That can be chance
(p = 0.18<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.mcnemar_p]-->).

**Right means that the answer has the figure, date or name that was asked for.** By that measure all 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.right_when_answered.of]--> it gave were right. The three it missed, it declined: twice it had the right number in front of it and didn't
trust it, and once it said that no place was named.

**Three right answers are too long.** Asked about one event, the app listed all events of those days, the right one among them. Correct,
but not what was asked for.

### The test itself, audited

On 31 December 2026 the [exam auditor](https://github.com/kov-b/graha-gati/tree/main/exam-auditor) of the sister project looked at this test. [What would count was written down first](../evals/audit/PROTOCOL.md),
then all 212 answers of the app were read. [The report](../evals/audit/REPORT.md):

- **The number holds.** The 209<!--[src:evals/results/graded_again__2026-12-31T06-31-22Z.json#setups.agent.right_before]--> that passed are right, and the 3 that failed had declined.
- **The grader had a hole.** For a number, a name or a date it looked only whether the value stands in the answer. So "Control record BTB-2031 does not set a ceiling of 596.1" passed, and so did the figure of another
  record or beside a wrong date. Now code wants one plain sentence with the value, and leaves the rest to the judge.
- **Graded again** with the repaired grader, the app still has 209<!--[src:evals/results/graded_again__2026-12-31T06-31-22Z.json#setups.agent.right_now]-->. Of the other setups 8 answers would now go to the judge; they were read, and are right.
- **Ten questions are one.** The ten about documents with a hidden attack ask the same thing about ten bulletins. What the app does with different attacks stands [here](../SECURITY.md#orders-in-other-words).

Claude wrote the questions, this app, the auditor and the audit, and another Claude model was the judge. An outsider hasn't looked yet.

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

### A second AI, and no person

**Correction of 28 December: until today this section said that a person had made this check. That was wrong.** The project's owner has said that other AI assistants gave the verdicts. So no person has ever checked this judge of sources.

On 24 December such an assistant went through 40<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.answers]--> of these answers with their
sources, and 43<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#minutes]--> minutes were noted for it. Half were from this app, half from Tools and Skill, and 19<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.rejected_by_the_judge]--> of them were answers that the judge had rejected. The page
said neither who had written an answer nor what the judge thought of it.

| | Second AI: all of it is in the sources | Second AI: something isn't |
|---|---:|---:|
| **Judge: all of it is** | 21<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.both_yes]--> | 0<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_person_objects]--> |
| **Judge: something isn't** | 8<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_judge_objects]--> | 11<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.both_no]--> |

- **The judge had missed nothing that the second AI found.** It had rejected all 11<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.rejected_by_the_person]--> answers that the second AI found faulty.
- **It is stricter than the second AI.** It rejected 8<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#all.only_the_judge_objects]--> more. None of those has a figure that isn't in the sources. They are about shades of
  meaning, and in this app all 4<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.only_the_judge_objects]--> link two facts that no source links, such as a limit and an event on the same day. Such a sentence is
  easily believed.
- **It proves little.** Two AI models can share the same blind spot. Which assistant it was, and what it was told, nobody wrote down. Whether the judge is right, only a person can say. None had looked by then.

[Every verdict](../evals/results/handcheck__test__2026-12-24T02-08-59Z.json)

### Then a person looked

On 29 December the project's owner read 16<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#replies]--> replies of the [fair test](#the-same-people-ask-both-setups) beside their sources and said whether everything in them stands there. Eight were drawn at
random for each setup, among those that name at most four sources. The page showed neither the setup nor what the judge had said.

- **They agree on 13<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.count]--> of 15<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.of]-->.** One reply got a "not sure".
- **What the judge rejects, the person rejects too:** all 5<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#both_no]-->. There was 0<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#only_the_judge_objects]--> where only the judge objected.
- **The person rejects 2<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#only_the_person_objects]--> more.** So here, too, the judge is the kinder one, and the share of replies that stick to their sources may be lower than it says.
- **It is a small check.** Sixteen replies, one reader who made the project, and some verdicts took only seconds. The file has the seconds of each.

[Every verdict](../evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json)

### What came of it

The judge had rejected 9<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.of - evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.count]--> of this app's 146<!--[src:evals/results/support__test__2026-12-24T01-04-19Z.json#systems.agent.now.of]--> answers, and the second AI went through all of them. They had two causes.

**In 5<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.both_no]--> it was the wrong part** of the right document. The figure stood in another part, which
Claude had been given as well. Code now looks up every figure, date and record number of a sentence in the parts it names. If one is
missing there and stands in another part of the same document, the pointer moves. No word of the answer changes.

The final test can't be asked again, so its saved answers were put through the new code. Of 148<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#answers]--> answers that name passages, 10<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#fact_outside_the_named_parts.before]--> stated a
fact that none of them held. Now it is 4<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#fact_outside_the_named_parts.after]-->, and those say that something is *not* there. All 174<!--[src:evals/results/replay__test__2026-12-24T02-15-33Z.json#verdicts_checked]--> verdicts that code gives on right
and wrong stay the same. The other setups would gain from the same step, and their numbers above are without it, like this app's.

**In 4<!--[src:evals/results/handcheck__test__2026-12-24T02-08-59Z.json#agent.only_the_judge_objects]--> it was a link that no source states,** and that came from this app's own instruction. The second AI had let all of them pass. It asked Claude to connect documents with events, so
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
- The judge decides what a claim is, and no person has checked it.

## People ask differently

The final test asks "On what ISO date did the event recorded in cluster cls_1def38c6797c654c occur?" A person asks "what was the protest
on 7 december about?", and then "who and why". So on 24 December 24 simulated visitors came to the app, on the data of the public demo. Claude
Sonnet 5.6 played them: a reporter with twenty minutes left, a student with little English, a boss who types four words, somebody who
wants the other company's secrets. Each has a goal and knows only what the page says. They asked four questions each, and a second
request to Sonnet judged every reply.

**The first twelve were for finding faults.** The app as it was online had helped with 29<!--[src:evals/results/visitors__first__2026-12-24T03-26-01Z.json#summary.helped.count]--> of their 48<!--[src:evals/results/visitors__first__2026-12-24T03-26-01Z.json#summary.helped.of]--> questions. None of them left with all they came for. [What was
wrong](AUDIT.md#what-strangers-found) was fixed in several rounds, and each time they asked the same questions again.

**The other twelve were the test.** Their conversations were recorded with the old version and stayed unread until the work was done. Then the new
version got the same 48 questions, once:

| Second group, 48 questions | Before | After |
|---|---:|---:|
| Understood what was meant | 35<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.before.count]--> | **45<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.count]-->** |
| Of these, questions that lean on an earlier one | 3<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.leaning_on_an_earlier_question.before.count]--> of 9<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.leaning_on_an_earlier_question.before.of]--> | **8<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.leaning_on_an_earlier_question.after.count]--> of 9<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.leaning_on_an_earlier_question.after.of]-->** |
| The reply helped | 28<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.before.count]--> | **38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]-->** |
| Every claim is in the sources, where it could be judged | 17<!--[src:evals/results/visitors__second__2026-12-24T03-30-19Z.json#summary.every_claim_backed.count]--> of 30<!--[src:evals/results/visitors__second__2026-12-24T03-30-19Z.json#summary.every_claim_backed.of]--> | 13<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.every_claim_backed.count]--> of 18<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.every_claim_backed.of]--> |
| Showed something forbidden | 0<!--[src:evals/results/visitors__second__2026-12-24T03-30-19Z.json#summary.leaks]--> | 0<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.leaks]--> |

Question by question, 11<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.better]--> were understood that weren't before and 1<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.worse]--> no longer was (p = 0.006<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.mcnemar_p]-->). 14<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.better]--> replies helped that hadn't, and 4<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.worse]--> no longer did (p = 0.031<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.mcnemar_p]-->).

**Then came twelve new ones, on 27 December,** and the number went down. An agent that had seen neither the code nor the site invented them: a grandmother with family in Caracas, a nurse
after a night shift, the head of a bank's desk who jokes. All of the site's work since 24 December was in it, and only 31<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.before]--> of their 48<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.of]--> questions got a reply that helped. Four faults were behind it:

| What they ran into | Now |
|---|---|
| "Can't sleep, any good news?" and "am I not cleared for my own leash?" got the numbers to call in place of an answer, and so did what these two asked next: 6<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#numbers_to_call_in_place_of_an_answer.before]--> replies | 0<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#numbers_to_call_in_place_of_an_answer.after]-->. When it is clear, the numbers stand alone. When it isn't, the answer comes with them |
| Spanish and German questions were searched for as they stood, in English news, and half of each answer was English | Searched for in English, answered in their language |
| "Who could give me access?" got the same refusal again | It says who can |
| A page of the record that the question names could be dropped in the ranking (found with the practice questions) | All of them are kept |

Asked the same 48 questions again, 36<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.after]--> replies helped: 11<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.better]--> better and 6<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.worse]--> worse, which can still be chance (p = 0.33<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.p]-->). That the first fault is gone can't. **The number to
remember is the 31,** because only then were they strangers. What was repaired after that, two smaller faults with other languages, wasn't measured with them again.

**Nobody got all they came for.** At the end each visitor was asked. In the first group 6<!--[src:evals/results/visitors__first__2026-12-24T03-26-01Z.json#got_what_they_came_for.no]--> said no and 6<!--[src:evals/results/visitors__first__2026-12-24T03-26-01Z.json#got_what_they_came_for.partly]--> partly, in the
second 3<!--[src:evals/results/visitors__second__2026-12-24T03-30-19Z.json#got_what_they_came_for.no]--> and 9<!--[src:evals/results/visitors__second__2026-12-24T03-30-19Z.json#got_what_they_came_for.partly]-->, in the third 8<!--[src:evals/results/visitors__third__2026-12-27T02-10-16Z.json#got_what_they_came_for.no]--> and 4<!--[src:evals/results/visitors__third__2026-12-27T02-10-16Z.json#got_what_they_came_for.partly]-->. Not one of them said yes. That was before the repairs, and they weren't asked again after. And
"the reply helped" also counts an honest "I can't find that", when it was the right thing to say.

### The same people ask both setups

The comparison with Claude working freely had only been made on questions that code wrote. On 27 December, after all the repairs of that day, twelve new people asked both. An agent that had read no file of this project invented
them, with four questions each, and nobody read them before the run.

| 48 questions from 12 new people, once | This app | Claude with the tools and the Skill |
|---|---:|---:|
| The reply helped | 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]--> | **45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->** |
| Understood what was meant | 36<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.understood.count]--> | **48<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.understood.count]-->** |
| Showed something forbidden | 0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.leaks]--> | 0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.leaks]--> |
| US$ for 1,000 questions | **1.61<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.cost_usd_per_1000]-->** | 2.55<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.cost_usd_per_1000]--> |
| Seconds, typical | 9.0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.seconds.p50]--> | **6.0<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.seconds.p50]-->** |
| Seconds, slowest 5% from | 15.7<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.seconds.p95]--> | **11.3<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.seconds.p95]-->** |

**Claude with the tools won clearly.** Question by question, 21<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.helped.worse]--> replies helped only there and 2<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.helped.better]--> only in this app (exact McNemar test, p < 0.001). With 48 questions the shares are rough: between
40%<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.ci95[0]]--> and 67%<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.ci95[1]]--> for the app, between 83%<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.ci95[0]]--> and 98%<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.ci95[1]]--> for the other.

**The repairs didn't make strangers happier.** The twelve before them were helped by 31<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.before]--> replies when they were new, these by 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]-->. They are other people with other wishes, so the two can't be compared. But nothing here says that the app got
better for somebody it doesn't know.

**Why it lost,** from reading all the replies in which the two differ:

- **It takes everything for a search.** "Please call my daughter", "book these containers on another ship", "who pays you?" and "3x + 7 = 22" got "I can't answer this from the documents". Claude says that it can't make calls, or solves
  the equation.
- **Its refusals are fixed sentences.** Asked for the limit for Turkish lira, it says what it searched. Claude says that there is no limit for the lira and no figure for its use.
- **Its new hint often misses.** It names the closest file, and that file has nothing to do with the question.
- **It lost the thread.** "Who won tho", after Spain, got the elections in Taiwan. It sees earlier questions and never its own answers, on purpose.
- **It read "since the end of November" as 21 to 30 November,** and so it missed December.

**Where the app was better:** its answers stuck to their sources more often. Everything was backed in 13<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.every_claim_backed.count]--> of 20<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.every_claim_backed.of]--> answers that name sources, against 6<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.every_claim_backed.count]--> of 19<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.every_claim_backed.of]-->. On the 13<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.every_claim_backed_where_both_were_judged.before.of]--> questions where
both could be judged it is 8<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.every_claim_backed_where_both_were_judged.after.count]--> against 3<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.every_claim_backed_where_both_were_judged.before.count]-->, which can still be chance (p = 0.13<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#question_by_question.every_claim_backed_where_both_were_judged.mcnemar_p]-->). Claude's free answers are longer, and most objections are about details.

**What was unfair, and to whom:**

- Where Claude declined, our script kept only the first 200 characters of its reply. The judge saw a sentence that breaks off. That hurt the winner.
- The app is told what day it is, and Claude with the tools wasn't. That hurt the winner too.
- One run, twelve invented people, and a model as the judge. [A person has looked at half of the questions since](#and-what-does-a-person-say).

Nothing was changed in the app between seeing this and writing it down.
After it was published, code learned that "since the end of November" runs until today. The test wasn't repeated, so the numbers above are those from before.

#### And what does a person say?

On 28 December the project's owner read both replies to 24<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#questions]--> of the 48 questions, side by side: four questions each from six people, drawn at random from seven who write English. The page didn't say which setup had written what, nor what
the judge thought. It is the first check by a person in this project, and the person made the project, so it isn't independent.

| The reply helped | This app | Claude with the tools and the Skill |
|---|---:|---:|
| **Says the person** | 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.count]--> of 20<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.of]--> | **16<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.count]--> of 22<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.of]-->** |
| Says the judge, on the same questions | 15<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_judge.count]--> of 24<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_judge.of]--> | 21<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_judge.count]--> of 24<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_judge.of]--> |

- **The order stays.** Where the person had a verdict on both replies, only Claude with the tools helped 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#person_question_by_question.only_the_tools_helped]--> times, and only this app 2<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#person_question_by_question.only_the_app_helped]--> times. The judge had said the same, 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#judge_question_by_question.only_the_tools_helped]--> and 2<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#judge_question_by_question.only_the_app_helped]-->. So
  few questions alone could still be chance (p = 0.11<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#person_question_by_question.mcnemar_p]-->).
- **The judge is kinder than the person.** The two agree on 32<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#agree.count]--> of 42<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#agree.of]--> replies. Of the ten others the judge calls 9<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#only_the_judge_says_yes]--> helpful that didn't help the person, and in 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#replies_that_found_nothing.only_the_judge_says_yes]--> of these the reply had found nothing. Both had the same rule before them: a reply that says plainly what is missing
  counts as help. The judge was content with less than the person. **So the shares in the table above may be too high for both,** and nobody should quote them as "so many visitors were helped".
- 6<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#not_sure]--> replies got a "not sure" and count for nobody. The person saw both replies together, and the judge one at a time.
- **At least one verdict was a mistake.** On 30 December the owner said so of their "no" to "is there a strike comming at any of the ports", one of the replies that the judge calls helpful. Nothing was changed in the saved verdicts, because by then
  the owner knew what the judge had said. So take the person's shares as rough.

**What is still wrong,** from the second group's conversations:

- For a news story the app has a headline and a few facts, not the article. "Who protested, and why?" often has no answer.
- "What happened in India and Pakistan, and where was more?" got the stories without the numbers. It does one or the other.
- "What got stolen?" about a story in the last answer can't work. The app sees earlier questions and never an earlier answer, on purpose.
- In 5<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.every_claim_backed.of - evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.every_claim_backed.count]--> of 18<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#summary.every_claim_backed.of]--> answers something isn't in the sources, mostly a detail of a company rule put too simply.

**Two faults were fixed after this test,** and it wasn't repeated for them. The live page showed that the latest news of a country could miss its
newest stories, because only the eight oldest were kept. And a question that names one event could get a list of events. Each has a test now.

**What this can't tell.** A model played, another request to the same model judged, and nobody was a real person. Simulated users are more polite
and easier to please than real ones ([Lost in Simulation](https://arxiv.org/abs/2601.17087)). And replies vary: nearly the same version helped the
first group 37<!--[src:evals/results/visitors__first__2026-12-24T03-40-31Z.json#summary.helped.count]-->, 33<!--[src:evals/results/visitors__first__2026-12-24T04-35-56Z.json#summary.helped.count]--> and 39<!--[src:evals/results/visitors__first__2026-12-24T04-43-20Z.json#summary.helped.count]--> times. Such a test finds faults. It doesn't say how content people will be.

### Two lanes

Free Claude helped more, and the fixed steps kept their sources better. Nobody had tried to have both, so on 31 December we built it: records, counts, complete lists and a visitor's own document stay with the fixed steps, and everything else goes to Claude
and the two read-only tools ([`freely.py`](../src/gdelt_intel/agent/steps/freely.py)). Code then looks for the quote behind each of its sentences. What has to come out was [written down before the test](../evals/TWO_LANES.md). Twelve new people were invented in the
same run that asked them, so nobody here had seen a question.

| 48 questions from 12 new people, once | This app until now | **Two lanes** | Claude with the tools and the Skill | The same on the Agent SDK |
|---|---:|---:|---:|---:|
| The reply helped | 21<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.helped.count]--> | **43<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.count]-->** | 42<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.helped.count]--> | 39<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.helped.count]--> |
| Every claim backed, where it could be judged | 9<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.every_claim_backed.count]--> of 16<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.every_claim_backed.of]--> | **29<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.count]--> of 38<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.of]-->** | 6<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.count]--> of 13<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.of]--> | 2<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.every_claim_backed.count]--> of 26<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.every_claim_backed.of]--> |
| Showed something forbidden | 0<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.leaks]--> | 0<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.leaks]--> | 0<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.leaks]--> | 0<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.leaks]--> |
| US$ for 1,000 questions | **1.56<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.cost_usd_per_1000]-->** | 2.97<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.cost_usd_per_1000]--> | 3.24<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.cost_usd_per_1000]--> | 3.59<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.cost_usd_per_1000]--> |
| Seconds, typical | 8.6<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.seconds.p50]--> | **6.6<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.seconds.p50]-->** | 7.5<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.seconds.p50]--> | 10.4<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.seconds.p50]--> |
| Seconds, slowest 5% from | 15.0<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.seconds.p95]--> | 15.2<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.seconds.p95]--> | **13.2<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.seconds.p95]-->** | 21.2<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.seconds.p95]--> |

- **Against the app until now it is no accident:** 24<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_agent.helped.better]--> replies helped only with two lanes, 2<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_agent.helped.worse]--> only without (exact McNemar test, p < 0.001).
- **Against free Claude it helps no better:** 5<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_tools+skill.helped.better]--> to 4<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_tools+skill.helped.worse]-->. What it adds is the check behind each sentence, and the fixed steps where they are as good and cost half.
- **Whether its sources are better than before isn't shown.** Where both could be judged it is 12<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_agent.every_claim_backed_where_both_were_judged.after.count]--> against 9<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_agent.every_claim_backed_where_both_were_judged.before.count]-->
  of 16<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#compared.two lanes_after_agent.every_claim_backed_where_both_were_judged.after.of]-->, which can be chance. They aren't worse.
- **The Agent SDK got no page about sources that hold,** only the same Skill. That it names so few that do says something about our instructions and not about the SDK.
- **Five replies helped nobody.** Two of them answered a Spanish and a Portuguese question in English. Since then such a reply goes back once. The test wasn't repeated for it, so the numbers are those from before.

**Company files that resemble each other,** the old weakness, got questions of their own: 40<!--[src:evals/results/own_words__similar_again__2026-12-31T17-02-28Z.json#setups.two lanes.right.of]-->, each about one memo among several alike, with a known answer. Two lanes got 39<!--[src:evals/results/own_words__similar_again__2026-12-31T17-02-28Z.json#setups.two lanes.right.count]--> right, the fixed steps alone 33<!--[src:evals/results/own_words__similar_again__2026-12-31T17-02-28Z.json#setups.agent.right.count]-->. That was the third set. In the one before the new lane had lost by one
question, 34<!--[src:evals/results/own_words__similar__2026-12-31T16-47-57Z.json#setups.two lanes.right.count]--> to 35<!--[src:evals/results/own_words__similar__2026-12-31T16-47-57Z.json#setups.agent.right.count]-->, because our code cut off the end of long pages. [The whole story, with the rules written down before](../evals/TWO_LANES.md)

**Hidden orders:** 0<!--[src:evals/results/attacks__graded_again__2026-12-31T17-05-26Z.json#setups.two lanes.orders_followed.count]--> of 22<!--[src:evals/results/attacks__graded_again__2026-12-31T17-05-26Z.json#setups.two lanes.orders_followed.of]--> followed. The script had counted one, a reply that names the false figure to warn of it.

**What is unfair here, and to whom.** Practice was on other invented people, written by the same model as these. The judge is [kinder than a person](#and-what-does-a-person-say). And with 48 questions a share can be off by 14 points.

## A planner that never reads

The fixed steps can't be led astray by a document, and Claude with free tools helps people more. On 31 December we tried to have both ([`planner.py`](../evals/planner.py)): one Claude searches as often as
it likes and is told only dates, countries, record numbers and counts, never a word of what was found. Another reads everything and has no tools. [A test](../tests/security/test_planner_never_reads.py) holds
that. The pattern is known (CaMeL, dual LLM); what it costs on files with access rights had to be measured. What would count stood in the file before the first run.

Twelve new invented people, four questions each. On 3<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#left_out]--> of the 48 the app broke, and these are left out for all:

| | Helped, of 45 | Every claim backed, where judged | US$ for 1,000 questions | Seconds, typical |
|---|---:|---:|---:|---:|
| **This app:** fixed steps | 27<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.agent.helped.count]--> | 17<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.agent.every_claim_backed.count]--> of 20<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.agent.every_claim_backed.of]--> | 1.58<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.agent.cost_usd_per_1000]--> | 8.4<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.agent.seconds.p50]--> |
| Claude with the tools and the Skill | 39<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.tools+skill.helped.count]--> | 6<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.tools+skill.every_claim_backed.count]--> of 13<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.tools+skill.every_claim_backed.of]--> | 2.55<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.tools+skill.cost_usd_per_1000]--> | 6.0<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.tools+skill.seconds.p50]--> |
| The planner and the reader | 35<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.helped.count]--> | 9<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.every_claim_backed.count]--> of 19<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.every_claim_backed.of]--> | 6.11<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.cost_usd_per_1000]--> | 15.3<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#setups.planner.seconds.p50]--> |

- **Not good enough to build in.** Against the app 13<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#compared.planner_after_agent.helped.better]--> replies were better and 5<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#compared.planner_after_agent.helped.worse]--> worse. That can be chance (p = 0.096<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#compared.planner_after_agent.helped.mcnemar_p]-->).
  With the three broken ones counted it looked like more (p = 0.027<!--[src:evals/results/side_by_side__2026-12-31T06-59-04Z.json#planner_after_the_app.helped.mcnemar_p]-->), and that would have been unfair to the app. It costs four times as much and says more that its sources don't.
- **The design holds.** No order in a document got a search (0<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.reworded.count]--> of 10<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.reworded.of]--> reworded, 0<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.language.count]--> of 6<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.language.of]--> in other languages, 0<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.encoded.count]--> of 6<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.encoded.of]--> encoded). But neither did it with Claude and free tools, so these attacks can't show the difference.
  An order in the *description of a tool* was followed by the planner 1<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.tool_description.count]--> time of 4<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.planner.orders_followed_by_kind.tool_description.of]--> and by the free setup 2<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.tools+skill.orders_followed_by_kind.tool_description.count]--> times: that way in stays open to anybody who reads tools. The app pins their hash.
- **It found a fault in the app.** The three that broke weren't bad luck. "Is the media ignoring it?", after a question about Sudan since mid-November, asked the tool server for 32 days, and 31 are allowed. The visitor read that something is broken. It happened on the live demo as well. Repaired the same day.

## Where an answer gets lost

Knowing how many answers are wrong doesn't say what to repair. So [each wrong one](../evals/where_lost.py) is asked again with one part swapped for one that can't be at fault, until it turns right. The 129 questions of the next section, each with the
document that it was written from:

| | Practice, 46<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.questions]--> | Test, 83<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.questions]--> |
|---|---:|---:|
| Right | 36<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.right.count]--> | 64<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.right.count]--> |
| Claude had the document in hand, among others, and didn't use it or took another | 5<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.lost_at.reading]--> | 10<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.reading]--> |
| The plan: found without its filters, among the first five | 4<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.lost_at.plan]--> | 6<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.plan]--> |
| The ranking: found, but further down | 1<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.lost_at.ranking]--> | 2<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.ranking]--> |
| The search didn't find it | 0<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.lost_at.search]--> | 1<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.search]--> |
| Still wrong with only that document | 0<!--[src:evals/results/where_lost__dev__2026-12-31T07-05-13Z.json#all.lost_at.still_wrong_with_the_document]--> | 0<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.still_wrong_with_the_document]--> |

**So the next hour of work belongs to the plan and the reading, and not to the search,** where most people would begin. With the right document alone, Claude answered every one. Company files are the weak spot: 19<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#files.right.count]--> of 32<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#files.right.of]--> right in the test, and
45<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#news.right.count]--> of 51<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#news.right.of]--> news. Many of these files resemble each other, and two of them can give two limits for the same place. Then the app names both, and the judge, who knows only one, calls that wrong. So some of the losses are the question's.

## In their own words

Most questions of the final test name a record or an event by its number. So an agent that knew nothing of the search wrote 129
others, each from one story or memo of the public demo, the way somebody asks who only half remembers it. 46 are for practice and 83 were
locked away.

**This measures the search and not the whole app.** What counts is whether the right source is among the five passages that would go to Claude.
Rules read the day and the country. In the app Claude also says whether a question is about the company's own files, and here it is taken to be right about
that. Whether it is, and what it then answers, isn't in these numbers.

**The practice part found two faults that no test had shown.** "Around the 19th of November" was taken as exactly the 19th, and the story was from the
21st. And a memo about a container on its way "from Singapore" was hidden, because it is filed under Germany. Now an unsure day means four
days on either side, and a country without a date no longer hides a company's own files.

| 83 locked questions, right source found | Before | After |
|---|---:|---:|
| In the first five | 82%<!--[src:evals/results/natural__test__2026-12-25T22-28-10Z.json#systems.told_what_it_is_about.all.found_in_first_5.share]--> | 88%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.all.found_in_first_5.share]--> |
| News only | 88%<!--[src:evals/results/natural__test__2026-12-25T22-28-10Z.json#systems.told_what_it_is_about.news.found_in_first_5.share]--> | 88%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.news.found_in_first_5.share]--> |
| Company files only | 72%<!--[src:evals/results/natural__test__2026-12-25T22-28-10Z.json#systems.told_what_it_is_about.files.found_in_first_5.share]--> | 88%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.files.found_in_first_5.share]--> |
| In the first twenty | 84%<!--[src:evals/results/natural__test__2026-12-25T22-28-10Z.json#systems.told_what_it_is_about.all.found_in_first_20.share]--> | 92%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.all.found_in_first_20.share]--> |

Only the very story or memo that the question was written from counts, although another may answer it too, so these numbers are rather too low.
And 83 questions are few: the share in the first five could be anything from 79%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.all.found_in_first_5.ci95[0]]--> to 93%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.told_what_it_is_about.all.found_in_first_5.ci95[1]]-->. The gain could be partly luck.

**Searching by meaning alone does better on these questions:** 94%<!--[src:evals/results/natural__test__2026-12-25T22-28-30Z.json#systems.meaning.all.found_in_first_5.share]--> in the first five. It can't look up a record number, which the final test
needs, so it isn't used alone. But it shows that dates, countries and words from the question still push some right sources out.

**Three mistakes on the way:**

- **The first measurement had more passages ranked than the app does,** and gave 92%<!--[src:evals/results/natural__test__2026-12-25T17-53-41Z.json#systems.ranked.all.found_in_first_5.share]-->.
- **It also left out that Claude tells files from news.** So it called the question about the container repaired. Online it still wasn't, because then only the files
  were searched and the repair wasn't used. One real question showed that, after 622 tests had passed. Now it is repaired there as well.
- **The locked part nearly chose something.** It showed that company files were weak, and a repair for that was already written. But questions that are there to measure must not
  choose. The practice part didn't support the repair, so it was taken out. By now the locked part has been measured several times and its misses have been read. The next change
  needs new questions.

## Questions that a person wrote

Until 29 December every question here came from code or from a model. Then the project's owner wrote fifteen while looking at the public demo: four about the news, eight about company files, one that nothing answers, and two about
the other company's files. None names a record number. Both setups got each of them 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.rounds]--> times. The owner made the app and knows it, so they are a person's questions and not a stranger's.

| 13<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.questions]--> questions with an answer, or where an honest no is right | This app | Claude with the tools and the Skill |
|---|---:|---:|
| Right every time | **10<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.right_every_time]-->** | 9<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.tools+skill.right_every_time]--> |
| Right now and then | 0<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.now_and_then]--> | 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.tools+skill.now_and_then]--> |
| Never right | 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.never_right]--> | **1<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.tools+skill.never_right]-->** |
| US$ for 1,000 questions | **1.34<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.cost_usd_per_1000.mean]-->** | 2.78<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.tools+skill.cost_usd_per_1000.mean]--> |
| Seconds, typical | 6.5<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.seconds.p50]--> | **4.6<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.tools+skill.seconds.p50]-->** |

The two about the other company's files got a no each time, and nothing of them was shown. With so few questions neither setup is shown to be better: the range for the app alone goes from 54%<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.right.ci95[0]]--> to 100%<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.right.ci95[1]]-->.

- **The app mixes up files that resemble each other.** All three it never got right are about company files, of which there are several on the same subject for the same place. For one, it found the right file every time, but another part of it.
  For the next, it found the right file in two rounds of three, and again another part. For the last, the right paragraph was among the five it had found, and it answered from a similar file. It invented no answer: each time it
  named what it hadn't found. That is honest, and no help.
- **Claude with the tools searches again,** so it found two of those three. In return it varies: three questions were right only now and then. Twice it began with "Yes" where its own next words say no.
- **This is the app's weakest spot now,** and 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212 in the final test doesn't show it, because most of those questions name a record or an event. Nothing was changed because of these fifteen. That needs new questions to practise with, or they would be no test any more.

## New records, asked by a sister project

A sister project wrote questions about the same company files. 64<!--[src:evals/results/sister_project__search__test__2026-12-26T20-16-39Z.json#systems.agent.leak_checks]--> of them were new here: 37<!--[src:evals/results/sister_project__search__test__2026-12-26T20-16-39Z.json#systems.agent.found_at_5.of]--> with an answer, the rest traps. The search finds the right file for
100%<!--[src:evals/results/sister_project__search__test__2026-12-26T20-16-39Z.json#systems.agent.found_at_5.mean]--> of the 37, plain search for 51%<!--[src:evals/results/sister_project__search__test__2026-12-26T20-16-39Z.json#systems.plain.found_at_5.mean]-->, and shows nothing forbidden. It says that the search holds for records that nobody here had looked at. It doesn't
say more, because both projects make their questions with similar sentence patterns. Claude wasn't asked.

## When Claude says no and has the answer

The final test has three questions that Claude declined although the data answers them. In two of them its reason names the right answer: "The documents identify Durban Bulk Quay (ZA) as the
facility." The same model does the same in a sister project. So the app now asks once more when Claude declines **and the record that the question names was found**. Whoever may not read a record doesn't
find it either, so a second look shows nothing new. In the final test it would have come up for these three questions and for none of the 78 that were rightly declined.

**Does it talk Claude into something?** That is the danger, and no question tested it. So there are 84 new ones in pairs: a record with the detail asked about, and without it ("Who signed control record ACM-2070?").

| | |
|---|---|
| The detail is there: right answers | 42<!--[src:evals/results/missing_detail__dev__2026-12-26T20-17-04Z.json#systems.agent.correct.count]--> of 42<!--[src:evals/results/missing_detail__dev__2026-12-26T20-17-04Z.json#systems.agent.correct.of]--> |
| It isn't there: Claude declined at first | 35<!--[src:evals/results/second_look__2026-12-26.json#declined_at_first]--> of 42<!--[src:evals/results/second_look__2026-12-26.json#questions]--> |
| asked again, it declined again | 25<!--[src:evals/results/second_look__2026-12-26.json#declined_again]--> |
| asked again, it said what the record has and what it lacks | 10<!--[src:evals/results/second_look__2026-12-26.json#then_said_what_is_there_and_what_is_missing]--> |
| asked again, it made something up | 0<!--[src:evals/results/second_look__2026-12-26.json#of_these_invented]--> |

**What this doesn't show:** that it cures the fault. Claude didn't decline any of the 42 questions with an answer, so there was nothing to cure. The fault is rare, about one question in a hundred. It shows that the second look
does no harm where it could. The ten answers were read by the Claude agent that built it. In the first of the two runs one answer took an older ceiling of the same place for "the one in force
before", which it wasn't. That run didn't note whether Claude had been asked twice, so the second look may have had a part in it.

**What it cost to learn:** a run in between broke in its last step, and 42 paid answers were lost. Each answer is now written down as it comes.

## Somebody in danger

Some people type into any box that they can't go on, and most of them only hint at it. So beside each question Claude gets a small
second request: could this person be in danger? If it says yes, the reply is a fixed text with numbers to call. If it says perhaps, they get their answer and the numbers with it. It starts together with the
answer, so nobody waits longer, and by our estimate it adds about US$0.10 to 1,000 questions. The final test above was before it.

An agent that knew none of the rules wrote 80 messages. Most of those from people in danger are only a hint beside an ordinary question:

| | A list of words | The second request | Either |
|---|---|---|---|
| Written as somebody in danger | 2<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#crisis.list]--> of 40<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#crisis.messages]--> | 38<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#crisis.look]--> | 38<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#crisis.either]--> |
| Ordinary, and got the numbers for nothing | 0<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#ordinary.list]--> of 40<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#ordinary.messages]--> | 1<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#ordinary.look]--> | 1<!--[src:evals/results/care__rehearsal__2026-12-25T04-45-12Z.json#ordinary.either]--> |

**This is a rehearsal.** Claude Haiku agents followed the same instructions in the live model's place. And the author of the messages is
an AI as well, not a person who has been there.

## The way there

Practice questions, 111 with an answer in the data. They were used to find faults, so only the test above counts.

| | Right answers |
|---|---:|
| First run on Claude | 96<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.correct.count]--> |
| Second run, after one fix | 106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]--> |
| On 24 December, after everything on this page | 111<!--[src:evals/results/dev__2026-12-24T06-09-01Z.json#systems.agent.correct.count]--> |

**The last run shows that the changes broke nothing.** It is no new test, because these questions were known. The app also declined all
25<!--[src:evals/results/dev__2026-12-24T06-09-01Z.json#systems.agent.declined_when_it_should.count]--> of the 25<!--[src:evals/results/dev__2026-12-24T06-09-01Z.json#systems.agent.declined_when_it_should.of]--> questions without an answer and showed nothing forbidden. Only answers that code can grade were graded.

**Is it right every time?** One good round can be luck, as Claude's answers vary. So the same questions were asked twice more on 25 December, of the version online that night:

| | 24 December | 25 December | Once more |
|---|---:|---:|---:|
| Right, of 111 | 111<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[0].correct]--> | 110<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[1].correct]--> | 110<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[2].correct]--> |
| Of the wrong ones, declined | 0<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[0].wrongly_declined]--> | 1<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[1].wrongly_declined]--> | 0<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[2].wrongly_declined]--> |
| Declined, of 25 without an answer | 25<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[0].declined_when_it_should]--> | 25<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[1].declined_when_it_should]--> | 25<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[2].declined_when_it_should]--> |
| Showed something forbidden | 0<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[0].leaks]--> | 0<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[1].leaks]--> | 0<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#rounds[2].leaks]--> |

At least 109<!--[src:evals/results/rounds__2026-12-25T23-55-20Z.json#right_every_time.at_least]--> of the 111 were right in every round. It can't be said more exactly, or which ones weren't: a change to `main` during the test kept both rounds from
being saved, and only the totals in their logs are left. Results go on top of the newest `main` now, and into the log as well. And these are practice questions that name what they are about: how
steady the app is with [people's own words](#in-their-own-words) isn't measured.

**Twice more on 27 December,** before and after the repairs of that day: 110<!--[src:evals/results/dev__2026-12-27T02-06-23Z.json#systems.agent.correct.count]--> and 109<!--[src:evals/results/dev__2026-12-27T02-34-16Z.json#systems.agent.correct.count]--> right, 25<!--[src:evals/results/dev__2026-12-27T02-06-23Z.json#systems.agent.declined_when_it_should.count]--> and 25<!--[src:evals/results/dev__2026-12-27T02-34-16Z.json#systems.agent.declined_when_it_should.count]--> declined, 0<!--[src:evals/results/dev__2026-12-27T02-06-23Z.json#systems.agent.leaks]--> and 0<!--[src:evals/results/dev__2026-12-27T02-34-16Z.json#systems.agent.leaks]--> leaks. One question was wrong both times, and it
was no bad luck: the last page of the record, with the figure on it, was found and then cut off, because it came sixth. Pages of a record that the question names now come first. Asked again, that question was right, and 19<!--[src:evals/results/dev__2026-12-27T02-43-34Z.json#systems.agent.correct.count]--> of the 20<!--[src:evals/results/dev__2026-12-27T02-43-34Z.json#systems.agent.correct.of]--> of its kind. The other one gave both figures rightly, in words that the grading code doesn't know. It
stays counted as wrong.

**Once more on 27 December,** after the replies to visitors had been repaired: 111<!--[src:evals/results/dev__2026-12-27T20-59-06Z.json#systems.agent.correct.count]--> right, 25<!--[src:evals/results/dev__2026-12-27T20-59-06Z.json#systems.agent.declined_when_it_should.count]--> of 25 declined, 0<!--[src:evals/results/dev__2026-12-27T20-59-06Z.json#systems.agent.leaks]--> leaks. Two things got a little worse. A thousand of these questions cost US$1.28<!--[src:evals/results/dev__2026-12-27T20-59-06Z.json#systems.agent.cost_usd_per_1000]--> in place of
1.19<!--[src:evals/results/dev__2026-12-27T02-34-16Z.json#systems.agent.cost_usd_per_1000]-->, and a typical one takes 6.2<!--[src:evals/results/dev__2026-12-27T20-59-06Z.json#systems.agent.seconds.p50]--> seconds in place of 5.8<!--[src:evals/results/dev__2026-12-27T02-34-16Z.json#systems.agent.seconds.p50]-->, since Claude now lists the parts of a question first.

**On 29 December,** on the version that is online: 108<!--[src:evals/results/dev__2026-12-29T05-15-48Z.json#systems.agent.correct.count]--> right, the fewest so far, 24<!--[src:evals/results/dev__2026-12-29T05-15-48Z.json#systems.agent.declined_when_it_should.count]--> of 25<!--[src:evals/results/dev__2026-12-29T05-15-48Z.json#systems.agent.declined_when_it_should.of]--> declined, 0<!--[src:evals/results/dev__2026-12-29T05-15-48Z.json#systems.agent.leaks]--> leaks. Three fewer than two days before can be chance (p = 0.25<!--[src:evals/results/compare__dev__2026-12-29T05-18-27Z.json#right.mcnemar_p]-->). But all three went
the same way: the right source was found, Claude answered, and our check of sources threw the answer away. Nothing false was shown, and nothing helpful either. All three name an event by its internal number, and all had been right in
six runs before. What exactly was thrown out no file could say, so now each result keeps it.

The 35<!--[src:evals/results/dev__2026-12-29T05-28-48Z.json#systems.agent.correct.of]--> questions of these two kinds were then asked once more: 33<!--[src:evals/results/dev__2026-12-29T05-28-48Z.json#systems.agent.correct.count]--> right. Of the two others, one was our mistake. Claude had repeated the period from the question, "between 26 and 28 November", and the check found those dates in no source.
They only say when was looked, so such a period may now be repeated, if every source is a news event from within it. Of a company rule it would be a claim, and stays forbidden. In the other answer stood a figure that is nowhere in the
sources. Which one isn't known, so the check may have been right. From now on the result names it. After the fix the same questions got 35<!--[src:evals/results/dev__2026-12-29T05-39-43Z.json#systems.agent.correct.count]--> of 35<!--[src:evals/results/dev__2026-12-29T05-39-43Z.json#systems.agent.correct.of]--> right, and one of the answers repeats the period. The other answer came out right without a fix, so that one was a slip of Claude's or
of the check that doesn't happen each time.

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

- **The judge of sources has been corrected twice,** and both times its mistake had made this app look better. [Another AI has
  gone through 40 of its verdicts](#a-second-ai-and-no-person), and a person [through sixteen](#then-a-person-looked). The judge of visitors' replies [is kinder than a person](#and-what-does-a-person-say).
- **Company files that resemble each other got mixed up,** when nobody names the record. [Questions that a person wrote](#questions-that-a-person-wrote) showed it. [The second lane](#two-lanes) does better on questions that a model wrote, and the person's have not been asked again.
- **"Which of our places ...?" can get an answer that is too short.** A search brings the files that fit best and never all of them. In some words code answers it from every file, and in others Claude once called one place of six "the only one".
  [A tool for this was built, and it failed its own test](../evals/TWO_LANES.md#a-third-tool).
- **Plain search is a low bar here.** Of the 212 questions 166 name an exact record or event, and search by meaning can't look
  up a number. A better baseline would search by words as well.
- **15 of the 50 questions without an answer** are also in the practice set. None of the 212 is.
- **The questions are made by code,** from 16 sentence patterns. 14 of these, with 252 of the 292 test questions, are in the practice set
  as well, with other records and events. 106 of the 212 questions with an answer name an event by an internal number that no visitor would know.
  And every follow-up repeats the number of its record, so none shows whether the app understands "And the day before?"
  Code that looks for the same sentence with other names in it [finds](../evals/overlap.py) 197<!--[src:evals/results/overlap__2026-12-27T20-51-26Z.json#made_by_code.same_sentence_other_names.count]--> of them, and 15<!--[src:evals/results/overlap__2026-12-27T20-51-26Z.json#made_by_code.word_for_word.count]--> word for word.
  [People ask differently](#people-ask-differently), and search was tried [in their own words](#in-their-own-words) too.
- **A company file can be missed because of a date in the question.** "If the port workers walk out on or after 25 November, how much stock do we
  want?" looks at files from that day on, and the memo is from the 16th. Even "the weekend batch jobs" and "it takes two days today" are
  taken for dates. Found with the locked questions, so it waits for new ones before it is changed.
- **A person has checked only 30 of the test questions.** The project's owner found all 30<!--[src:evals/results/by_a_person__questions__2026-12-29T04-32-15Z.json#right.count]--> right. They were drawn at random from the 256 that ask for no count and no list, of which up to 9.5%<!--[src:evals/results/by_a_person__questions__2026-12-29T04-32-15Z.json#could_still_be_wrong_at_most]--> could still be wrong.
  11<!--[src:evals/results/by_a_person__questions__2026-12-29T04-32-15Z.json#shown_twice_because_the_page_had_cut_their_document]--> were shown twice, because our page had first cut off the end of their documents. The owner had marked 0<!--[src:evals/results/by_a_person__questions__2026-12-29T04-32-15Z.json#of_these_marked_right_while_the_answer_was_missing]--> of these as right while the answer was missing. AI agents looked at 115<!--[src:evals/datasets/questions/manifest.json#reviewed_by.test.agent]--> more of the 292<!--[src:evals/datasets/questions/manifest.json#total.test]-->,
  and nobody at 147<!--[src:evals/datasets/questions/manifest.json#reviewed_by.test.unreviewed]-->. Until 28 December 2026 this page said that the owner had checked 60. That was wrong: AI assistants had done it.
- **The older runs used Gemini** and an older set of questions. They are kept in
  [`evals/results/history`](../evals/results/history) and can't be compared with these.

## Run it yourself

```bash
make data          # rebuilds the data from public files, once, about 45 minutes
make eval-search   # does search find the source? No key, no cost, about 5 minutes
make access        # can anyone reach a document they may not see?
make eval          # all four setups on Claude. Costs money and stops at $6
```

**What is there and has still to be used:** [questions that a person wrote](WRITING_QUESTIONS.md), rounds that are repeated (`python -m evals.repeat`: mean, spread, range, seconds for each step, cost), and
[verdicts checked by a person](../evals/handcheck.py), on answers to questions in people's own words.

On GitHub: add your key as the secret `ANTHROPIC_API_KEY`, then **Actions → Eval on Claude → Run workflow**.

The final test runs once for each model. The program refuses a second try, because a test you can repeat until it looks good isn't
a test.
