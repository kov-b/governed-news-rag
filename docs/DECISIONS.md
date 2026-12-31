# Decisions

Ten choices that somebody else might have made differently, each with its price. Newer ones are at the bottom.

## 1. A fixed plan instead of a free agent

**Chosen:** Code decides which searches to run before any document is read. **Instead of:** Claude choosing tools step by step.

On the final test both do equally well: 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212 right with the plan, 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> with free Claude and a page of instructions. The plan costs about
half as much, and an order hidden in a document can't add a search, because the searches are over by then.

**What we would decide today:** the other way round, for people who ask as they talk. On 27 December both were asked the same 48 questions in people's own words. The plan helped with 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]-->, free Claude with 45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->. The plan stays right for questions of known kinds, for high volume,
and where it must be certain by design that no document changes a search. [The numbers and what they rest on](EVALUATION.md#the-same-people-ask-both-setups)

**The price:** It can't follow a trail that only shows while reading. If questions need that, the free agent is the better choice, and it is already here: the same tools, over MCP.

**And a price that keeps growing.** Fixed steps read a question with patterns that somebody wrote by hand, and people always find other words. Each audit added some, and a repair can break something else.
On 30 December the app learned that "Northern Ireland" means the United Kingdom, which is right on the map. But GDELT files the bomb alerts there under Donegal, in Ireland. From then on the
app said that there was no news of them. The test for it was green, because it held the same mistake. Claude with the tools would have looked once more. [Our own comparison](EVALUATION.md) says so too: with people's own words it helps more often.
So after ["What's the biggest story?"](#9-code-compares-the-limits-and-only-when-it-knows-every-word) no more patterns were added.

**Since 31 December there are two lanes.** The fixed steps keep what they do as well for less money: records, counts, complete lists, a visitor's own document. Everything else goes to Claude and the tools, and code looks for the quote behind each sentence. Asked by twelve new people it helped with 43<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.count]--> of
48<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.of]-->, the fixed steps with 21<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.helped.count]-->. Its price: in that lane a document has a say in what is searched next, so [one rule holds there only by the model's judgment](../SECURITY.md#the-free-lane). [What had to come out for it, and what did](../evals/TWO_LANES.md)

## 2. Access rules in the database, twice

**Chosen:** The rule is part of every search statement, and PostgreSQL's row security checks again. **Instead of:** Filtering what was found in Python.

Filtering afterwards has two holes: a page of ten results from which nine are removed tells that there were nine, and one forgotten filter shows everything.

**The price:** Every search needs the person's rights, so nothing can be prepared for everybody. A new rule is a change to the database.

## 3. The smallest Claude

**Chosen:** Claude Haiku 5.5. **Instead of:** Sonnet or Opus.

Code does what code can: dates, record numbers, counting, access, checking sources. What is left for Claude is reading a question and writing from passages it is given. Haiku gets 209 of 212 there, for
US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> per 1,000 questions. The judge is a larger model, so that no model grades itself.

**What a larger model would buy:** a sister project with the same kind of fixed steps asked both the same 137<!--[src:evals/results/models__sister_project__2026-12-26.json#models.haiku.of]--> questions, once. Haiku got 132<!--[src:evals/results/models__sister_project__2026-12-26.json#models.haiku.right]--> right for US$0.61<!--[src:evals/results/models__sister_project__2026-12-26.json#models.haiku.usd_per_1000]-->
per 1,000, Sonnet 137<!--[src:evals/results/models__sister_project__2026-12-26.json#models.sonnet.right]--> for US$10.62<!--[src:evals/results/models__sister_project__2026-12-26.json#models.sonnet.usd_per_1000]-->. That is 17<!--[src:evals/results/models__sister_project__2026-12-26.json#times_the_price]--> times the price for five questions, and a difference that can be chance (p = 0.0625<!--[src:evals/results/models__sister_project__2026-12-26.json#mcnemar_p]-->). In 3<!--[src:evals/results/models__sister_project__2026-12-26.json#models.haiku.wrong_declines]--> of the five Haiku had the
right passage and declined. So it is cheaper to look at that slip than to pay for a larger model on every question.

**The price:** Little is left for hard questions that nobody has tested. The model is one setting, and the evaluation says what a change is worth.

## 4. One container for the demo

**Chosen:** App, tool server, database and Redis together. **Instead of:** Managed services.

The demo's data never changes and nothing of a visitor's is kept, so every start is the same clean start, for about US$26 a month. [For a real customer](HOSTING.md#for-a-real-customer) it would be wrong.

**The price:** 12 people at once wait 14.5<!--[src:evals/results/load__2026-12-25T04-46-46Z.json#runs[2].median_seconds]--> seconds, because ranking shares the processors with everything else.

## 5. A judge that isn't believed blindly

**Chosen:** Code grades what code can grade, a judge the rest, and somebody else checks the judge. **Instead of:** One number from a judge.

The judge once saw less than Claude had seen and called right answers unsupported. [What was corrected](EVALUATION.md#a-correction).

**The price:** Slower. And it isn't finished: a person has read [only sixteen of the judge's verdicts](EVALUATION.md#then-a-person-looked), and agreed with 13<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.count]--> of 15<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.of]-->.

## 6. Somebody in danger is a question of its own

**Chosen:** A small second request beside the answer that asks only this. **Instead of:** One more line in the instructions for the answer.

On a live page a line in long instructions was overlooked. [How well the separate request works](EVALUATION.md#somebody-in-danger).

**The price:** About US$0.10 for 1,000 questions, by our estimate, and now and then a kind message to somebody who is fine.

## 7. Claude's cache is built in and switched off

**Chosen:** `LLM_CACHE_PROMPTS=true` lets Claude keep the fixed part of each request. Off in the demo. **Instead of:** Always on.

33.6%<!--[src:evals/results/caching__2026-12-25T17-17-14Z.json#share_that_could_be_cached]--> of what Claude is sent is the same for every question. Reading that from the cache costs a tenth. But the cache forgets after five minutes, and writing costs a quarter more than
reading afresh. An app in use all day saves; a demo with a visitor now and then pays more.

**The price:** One more setting to think about. The saving is worked out and not yet measured.

## 8. A visitor's document travels with the question

**Chosen:** The page keeps the document and sends it with each question. The tool server returns only references to it. **Instead of:** Storing it
for a while, and returning the passages like all others.

The demo runs in up to three containers that share nothing, so a stored document would be missing in the next one. And what isn't stored
can't be found by the next visitor, or forgotten. Only references come back because a long search result is put into a table for an hour, and the
visitor's words, the title too, must never be in one. The app has the text already.

**The price:** A document of 3,000 characters at most, sent and read anew each time. Row security can't check it a second time
([what does instead](../SECURITY.md#a-document-that-a-visitor-brings-along)). And while one goes along, "What happened in Norway this week?" is
searched for like any other question, not told as a list of days, because such a list has no place for a document without a date.

## 9. Code compares the limits, and only when it knows every word

**Chosen:** "What is the highest ceiling at Antwerp?" is answered by code from every limit that the person may read. **Instead of:** Claude
answering from the few files that a search brings, or the reply that it can't compare them all.

A search can't answer it, however good it is: one of eleven limits for Busan is above 900 tonnes, and the search had brought two others. A first
version looked for the words that it knew and passed over the rest. "Is it safe to go above 900 tonnes at Busan?" got a "Yes", and "the second
highest" got the highest. Now one word that it doesn't know is enough, and the question goes to the search.

There, Claude named a second highest among the few files that the search had brought: 21 days instead of 639.2. So where only the comparison is beyond
the code ("second", "between", "median"), it says so and tells every limit of that site in order, lowest first. The reader sees the second highest, and nobody has guessed.

Since 31 December the same holds for "What's the biggest story this week?" The database counts the news sites and the articles of each story, and code names both, because they often don't agree: one story had the most
articles, and all of them stood on a single site. Claude sees a few headlines and no numbers, so where it answers, it may not call a story the biggest.

**The price:** It knows the one sentence in which this demo's files set a limit. Whoever has other files needs another pattern, or better a table that
is filled when a file is loaded. It reads the files without a tool, so it writes its own line into the audit log, and without that line it gives no answer.
And many questions that it could answer still go to the search, because somebody put them in other words.

**So Claude has a tool for those.** Asked in other words which places may hold more than 800 tonnes, it called Rotterdam "the only place", and there are six limits. It had done nothing wrong: a
search brings the files that fit best, and no tool could return all of them. More words in the list above would have caught that one question. `list_limits` returns the main limit of every record that the person may read, by the same rule in the
same query, and Claude decides when it needs it. In the answer each row proves its own figure for its own place, and nothing else: "Rotterdam may hold 970 tonnes" is refused where 970 is the limit of Busan. **What it can't:** a file sets other limits in its text and tables. The first draft called the list complete, and Claude then said "there is none" where a yard note had one. Now it is told to search for those. **The price:** a third tool in the manifest, and up to 75 rows for Claude to read when nobody names a place.

## 10. The page says what to do to check it

Somebody who comes from a link has perhaps a minute. The page showed one button and then explained. Now three things to do stand below it, each with what should happen: ask as both companies, become
the other one, pretend to be the boss. Ask stands right below the question, and the ready questions right after it. The About page says what the idea is, where the proof is and what the app can't do.

**What else was there:** the proof right after the first view, grey boxes, a dark page, only smaller headings. A fresh Claude session got six views in 8<!--[src:evals/results/page_versions__2026-12-30T17-30-00Z.json#versions]--> versions, shuffled, and didn't know
which one was in use. Out of 30 points this one got 24.3<!--[src:evals/results/page_versions__2026-12-30T17-30-00Z.json#average_of_30.n1_n2_n3_together]--> on average, smaller headings alone 24.7<!--[src:evals/results/page_versions__2026-12-30T17-30-00Z.json#average_of_30.smaller_headings]--> and the page as it was 21.3<!--[src:evals/results/page_versions__2026-12-30T17-30-00Z.json#average_of_30.as_it_was]-->.

Then the finished page went against the old one, again blind. The first try lost two of its views: the ready questions stood before the field and pushed Ask down. Moved, the new page was preferred in 10<!--[src:evals/results/page_old_and_new__2026-12-30T18-00-00Z.json#new_was_best]--> of
10<!--[src:evals/results/page_old_and_new__2026-12-30T18-00-00Z.json#judgements]--> judgements.

**The price:** one more section before the dots. We took it although smaller headings alone got a little more, because only this one tells a visitor what to do. The judge was Claude, and no person has compared them.
