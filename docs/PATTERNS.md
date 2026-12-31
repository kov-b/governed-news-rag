# Answers from documents that not everybody may read

People ask, Claude answers from the company's own documents, and nobody learns anything they may not read. This page says how to build that,
how to decide, and what to ask first. It comes from building this project, not from work with customers.
To copy: [one file that does all of it](../examples/permission_aware_rag), and [a version where Claude is free](../examples/agent_sdk).

## The pattern

1. **Know who is asking.** From a signed token, never from the question or the model.
2. **Plan before reading,** where no document may have a say. Claude turns the question into searches, and after that no document can add one. Where people ask freely, let Claude search again, and have it [copy the words that prove each sentence](../src/gdelt_intel/agent/steps/freely.py).
3. **Search with the rule inside the query,** before ranking. A forbidden passage is never fetched, so it can't reach Claude, a log or a cache.
4. **Let Claude answer in a form that code can check:** sentences, each with its sources. Code removes what wasn't found or isn't allowed.
5. **Refuse in one way.** The same words for "doesn't exist" and "you may not read it". A fault is called a fault.

## How to decide

### Fixed plan or free agent?

| | Fixed plan | Claude decides |
|---|---|---|
| Can a planted text change what happens next? | No | Yes, within what this person may read |
| Can the second search depend on the first? | No | Yes |
| Right answers in [our test](EVALUATION.md#the-final-test), of 212 | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]-->, with a Skill 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> |
| Price of 1,000 questions there | US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> | US$1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]-->, with a Skill 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> |
| Take it when | strangers can write into the documents, or most questions need one round | people really ask things that need several steps |

The quality is about the same, so it isn't the reason to choose. If you let Claude decide, give it only tools that read. Once it can also send
something out, a planted text can use that.

### Where do the rules live?

| | In the database | In the app's code |
|---|---|---|
| Somebody writes a new query and forgets the rule | Row security still holds | Everything is open |
| The rights are complicated, or live in another system | They have to be copied, and kept up to date | They can be asked for each time |

Do both: the database for every read, and code once more before an answer is shown. What to avoid is a finished list that code filters:
forbidden hits take up the places, and one forgotten line is a leak.

**And then count what is missing.** A vector index asks "what is near?" before "whose is it?". With 500 companies in one table ours lost a company's own
documents, without an error. [What broke, and what helped](SCALING.md)

### Where do the sources come from?

Typed sentences with ids, as here, let code drop a single sentence. Claude's own
[citations](https://platform.claude.com/docs/en/build-with-claude/citations) point at the exact words, but can't be combined with a typed
answer. Either way the pointer only says where to look, not that the sentence is true.

### What to measure first?

1. **Leaks.** Every kind of person against every document they may not read. Needs no model and no key ([`make access`](../SECURITY.md#checking-it-yourself)).
2. **Does search find the right passage?** Also free. If it doesn't, no prompt will help.
3. **Both kinds of refusal, side by side:** refused rightly, and refused although the answer was there.
4. **Right answers** to questions that people really asked, judged by somebody who knows.
5. Only then price, speed and the wording of prompts.

## Mistakes we made ourselves

- **We measured what was easy.** Code wrote the test questions, and the scores were great. Of the replies to visitors who asked in their own
  words, 38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]--> of 48<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.of]--> helped. And these visitors [were simulated](EVALUATION.md#people-ask-differently), too.
- **An AI wrote the labels that were called human,** and another was [checked against them](AUDIT.md#the-ones-that-mattered-most). It happened to us twice:
  [the second time](EVALUATION.md#a-second-ai-and-no-person) in the check of the judge. So ask who made a label, and keep something that proves it.
- **Perfect refusals hid a worse problem:** 39%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]--> of the
  questions with an answer [were declined too](AUDIT.md#the-ones-that-mattered-most).
- **What ran wasn't what had been measured.** Twice: [a model that was never loaded](AUDIT.md#the-ones-that-mattered-most), and
  [a setting that stood only in an example file](AUDIT.md#what-strangers-found).
- **The leak check looked for the secrets of an older set of documents.** It [couldn't have found a leak](AUDIT.md#what-the-second-look-found).
- **Search didn't know record numbers.** "What does ACM-2048 say?" was [the main reason for missing answers](AUDIT.md#what-the-second-look-found).
- **The planning step could read earlier answers,** and an answer repeats what stands in documents. So a planted text
  [had a way in](AUDIT.md#what-strangers-found) after all.
- **We tested with two companies.** With 500 the search [left out documents and was slow](SCALING.md), and nothing said so.
- **The daily spending limit never counted a cent.** [Try every limit](AUDIT.md#what-the-second-look-found) by running into it.

## A first conversation with a customer

**Who may read what**
- [ ] Where is that recorded today? In a system we can ask, in folders, or in people's heads?
- [ ] Somebody changes teams. How soon must their old documents be out of reach?
- [ ] A confidential document contradicts an open one. What should a person be told who may read only the open one?
- [ ] Who writes these documents? Do mails, tickets or web pages from outside get in?

**When the answer is wrong**
- [ ] What happens then, and who notices? Is a wrong answer worse than none, or the other way round?
- [ ] Does a person read the answer and decide, or does something follow from it by itself?

**How much, how fast**
- [ ] How many documents, in which languages and formats, and how often do they change?
- [ ] How many questions a day, how many at the same moment, and how long may one take?
- [ ] Where may the data go, how long may it be kept, and who may read the logs?

**How we'll know that it works**
- [ ] Can we see 30 questions that people asked last month, in their own words?
- [ ] Who says which answer is right? By name, and with time set aside for it.
- [ ] What do people do today instead, how long does it take, and what result would make you stop?

If the first question has no answer yet, start there. Everything else on this page depends on it.
