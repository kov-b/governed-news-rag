# When something is wrong

For whoever looks after [the public demo](HOSTING.md). It says what each e-mail means and what to do first.
The commands are for [Cloud Shell](https://shell.cloud.google.com), in the folder of this repository, after a `git pull`.

**Google's e-mails begin once somebody has run `deploy/setup.sh`.** [How it is run](HOSTING.md) says whether that has happened. Until then only
GitHub writes: once a day it asks the demo a question whose answer is known.

**Who is told.** Google writes to the address that was given to `deploy/setup.sh`. Run it again to change it. About the cost Google also
writes to whoever administers the billing account. GitHub writes to the person whose change started a release that failed.

## What each e-mail means

Google writes once when a problem begins and once when it is over.

| E-mail | What happened | What to do first |
|---|---|---|
| **The demo is down** | Two places in the world couldn't open `/health` for three minutes. | Open the page. Was there a release in the last hour? Then [go back](#a-bad-release). Otherwise look at [the log](#look-at-the-log). A part that dies takes the container with it, and Google starts another one. |
| **The other site is down** | The same, for the second address. | It has nothing to do with this repository. |
| **Questions end with an error** | In half an hour at least three questions, and more than one in five, ended with an error of ours. | Did "The day's limit is reached" come as well? Then that is the whole reason. Otherwise: a release? [Go back](#a-bad-release). |
| **Answers are slow** | Half of the answers in the last half hour took longer than 30 seconds. | Search [the log](#look-at-the-log) for `slow_answer`: every answer of more than 15 seconds leaves the time of each step there. `claude_ms` is the biggest number: [Claude](https://status.claude.com). It is `rerank_and_compact`: look at the charts, three containers awake are a crowd, and it passes. |
| **Claude doesn't answer** | Claude refused us, or three answers were lost in half an hour. | [See below](#claude-doesnt-answer). |
| **The day's limit is reached** | One container has spent its dollar or answered its thousand questions. | [See below](#the-days-limit-is-reached). |
| **A budget alert** | This month costs more at Google than you said, or will. | [Billing](https://console.cloud.google.com/billing) > Reports, by service. Claude isn't in it. |
| **Deploy failed** (GitHub) | The new version didn't pass its check. Visitors still get the old one. | Nothing is urgent. The log of the run says which check it was. |
| **The demo is awake failed** (GitHub) | Once a day a question is asked whose answer is known. It wasn't right. | The log of the run says what was wrong, and names the cause if it is Claude. |

## Claude doesn't answer

Visitors read that the fault is ours. The reason is a number, in the charts and in the log:

```bash
gcloud logging read 'jsonPayload.event="llm_failed"' --freshness=1h --limit=5 --format='value(timestamp,jsonPayload.status,jsonPayload.error_type)'
```

| Number | Reason | What to do |
|---|---|---|
| 401 | The key is wrong, withdrawn or has expired. | Make a new one [at Anthropic](https://platform.claude.com/settings/keys), then `NEW_KEY=1 bash deploy/cloud-run.sh`. It asks for the key and tries it first. |
| 402 | The credit is used up, or the payment failed. | Pay [at Anthropic](https://platform.claude.com/settings/billing). Nothing has to be started again. |
| 400 | A spending limit that you have set at Anthropic, or a request that Claude can't accept. | Look at the limits there first. If they are fine, the last release is to blame: [go back](#a-bad-release). |
| 403, 404 | The key may not use this model, or the model is gone. | The model is `LLM_MODEL` in `deploy/Dockerfile`. Another one has to be evaluated first. |
| 429, 500, 529 or 0 | Too much at once, trouble at Anthropic, or no connection. | Look at [Claude's status](https://status.claude.com) and wait. A 429 that stays is the monthly limit at Anthropic. |

## The day's limit is reached

Nothing is broken. This limit is what keeps a stranger from running up the bill. The container says so to its visitors until midnight UTC, and the
others go on until they reach theirs. A container that starts anew also counts anew, and so does a release.

To allow more, change `API_DAILY_SPEND_LIMIT_USD` or `API_DAILY_REQUEST_CAP` in `deploy/Dockerfile`. There can be three containers, so
three times that much can be spent in a day, and again after a release.

## A bad release

```bash
bash deploy/rollback.sh
```

Visitors get the version before, in about a minute. It says what it did and how to undo it, and checks the result. **Then take the bad change
back on main** (`git revert`) before the next release, which brings main as it is then, by hand or by the workflow. Where the workflow is set
up ([it isn't yet](HOSTING.md#how-it-is-run)), this pauses it: `gh workflow disable deploy.yml`, and later `enable`.

## Look at the log

```bash
gcloud logging read 'resource.labels.service_name="governed-news-rag" severity>=WARNING' --freshness=1h --limit=50
```

The app writes no questions and no answers there, so it can't tell you what somebody asked. Google's own line for each request has the
visitor's address in it: don't pass it on. Lines with the same `trace_id` belong to the same question.

## Try an alert

Until somebody has done this once, nobody knows whether the e-mails arrive. It writes one line into the log, as the app would, and disturbs
no visitor. "The day's limit is reached" should come within a quarter of an hour, and half an hour later that it is over.

```bash
gcloud logging write alert-trial '{"event":"turned_away","scope":"api_daily_spend"}' --payload-type=json \
  --monitored-resource-type=cloud_run_revision \
  --monitored-resource-labels=project_id=$(gcloud config get-value project),location=us-west1,service_name=governed-news-rag,configuration_name=governed-news-rag,revision_name=trial
```

## What no e-mail tells you

- **That an answer is wrong.** The daily check knows one right answer. Beyond that there is the chart of what visitors said, and [the evaluation](EVALUATION.md).
- **That a document got to the wrong person.** The daily check tries it with one document, and the tests try it with many before every release.
