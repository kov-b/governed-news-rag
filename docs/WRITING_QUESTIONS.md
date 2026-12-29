# Writing questions for the evaluation

*For whoever wants to test this app, or one like it, with questions of their own. No programming.*

The 442 questions of the evaluation were made by code, and most of them name an exact record. People ask otherwise. So there is a place for questions that a person wrote:
[`evals/datasets/people/questions.csv`](../evals/datasets/people/questions.csv). It opens in any spreadsheet. The first fifteen are [the project owner's](EVALUATION.md#questions-that-a-person-wrote). Nothing that a model wrote may go in there.

## One line, one question

| Column | What goes in | Example |
|---|---|---|
| `written_by` | Your initials, or a letter for somebody you watched | `KB` |
| `written_on` | The day | `2026-12-28` |
| `use` | `practice` to find faults with, `test` to measure with | `test` |
| `asked_as` | Who asks: `acme_corp`, `beta_bank` or `global_public`, then `:public`, `:analyst` or `:restricted` | `acme_corp:analyst` |
| `kind` | `news`, `own files`, `both`, `count`, `not there` (nothing answers it) or `not yours` (somebody else's file does) | `own files` |
| `question` | What you would really type, with your typos | `how long can a container wait in antwerp before we pay` |
| `expected_answer` | The fact that has to be in the answer, in a few words. Empty for `not there` and `not yours` | `72 hours` |
| `source_documents` | The title of the file or story where it stands | `Antwerp yard rules` |
| `notes` | Whatever helps later | |

## How to write a hundred

1. Open the demo and read ten stories or files. Close them.
2. Write from memory what you would ask about them a week later. Don't look again, and don't copy a sentence.
3. Look the right answer up, and write it down with its source.
4. For every ten questions, write two that nothing answers, and one about a file that this person may not read.
5. Decide `practice` or `test` by a coin. Whoever changes the app may only look at `practice`.

Ten an evening is plenty. A hundred give a share within about ten points either way, two hundred within about seven.

**Don't write a record number** such as ACM-2048. Nobody remembers those, and they make it too easy.

## Is it all right?

```bash
uv run python -m evals.people    # each line is read, and what is wrong is said with its number
uv run python -m evals.overlap   # record numbers, and the same question in practice and test
```

Asking them costs money: `uv run python -m evals.repeat --questions people` asks each of the practice questions three times, of the app and of Claude with the tools.
