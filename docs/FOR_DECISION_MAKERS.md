# For the person who decides, without technical words

**The problem.** Your people lose time looking for answers in news and in your own files. A chatbot would be quick, but it raises two worries: it may invent something, and it may tell somebody what they aren't cleared to read.

**What this shows.** One assistant for both kinds of information. You ask in your own words. It answers in a few sentences and names the source of each one, so you can check it. When it finds nothing, it says so.

**Who sees what.** Think of a librarian who only walks to the shelves you may use. What isn't yours is never fetched, so the assistant can't let it slip, whoever asks and however they ask. We tried 2,160<!--[src:evals/results/access__2026-12-26.json#probes]--> times to get at
a secret document. It worked 0<!--[src:evals/results/access__2026-12-26.json#leaks]--> times.

**How good it is.** Asked for something your files or the news contain, by name or number, it was right 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> times out of 212<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.of]-->. Asked in loose, everyday words by twelve
made-up visitors, 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]--> of 48<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.of]--> replies helped. With the same tools and a freer hand Claude helped with 45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->, for about one and a half times the price, and it didn't show anybody anything forbidden either.

**What it costs to run.** Claude costs about US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> for a thousand questions. The computer it runs on costs more than that.

**What it is not.** A demo with two invented companies. No real customer has used it, and nobody from outside has checked its security. Before your own files go in, you would want both.

**Three questions to ask before you begin:**

1. Which twenty questions do your people ask every week, and who knows the right answers today?
2. Who decides who may read which file, and is that written down anywhere?
3. What is worse for you: an answer that is missing, or an answer that is wrong?

**Two ways to build it,** and which one we would recommend to whom: [Fixed steps, or Claude with tools?](FIXED_STEPS_OR_TOOLS.md)

[Try it](https://governed-news-rag-rhlixkdzga-uw.a.run.app): press "Ask as both companies". It takes ten seconds.
