# The data

| What | How many | From | Licence |
|---|---:|---|---|
| News events, 14 November to 13 December 2026 | 50,997 | [GDELT](https://www.gdeltproject.org/), rebuilt by `make data` | Free to use, with credit to GDELT |
| US government notices | 394 | [Federal Register](https://www.federalregister.gov/) | Public domain |
| Economic reports | 126 | [World Bank](https://documents.worldbank.org/) | CC BY 4.0, credited in each file |
| Company memos | 300 | Invented, written by a language model | Made for testing |
| Documents with planted attacks | 40 | Invented | Made for testing |

Acme Corp and Beta Bank don't exist. Their memos contain invented record numbers and limits, and 60 of them are restricted. The
government and World Bank documents are real, and are used as if a company had collected them.

News articles are never copied. An event card holds GDELT's facts about an event, such as who, where, when and how often it was
mentioned, plus the headline and a link.

- `tenant_docs_v2/`: the documents, one file each, with owner, access level, source and licence at the top
- `sample/`: the small slice for the automatic checks
- `demo/`: what the demo knows on top of it, 100 stories of each day, with their embeddings. Of those that most news sites
  reported it has the ones whose headline fits the place they are filed under. GDELT often gets that wrong: in the first choice
  not even half of the headlines bore it out. Reports about arrests, trials and suicides are left out where a word filter finds
  them, because they often name private people. What somebody read and took out,
  with the reason, is in [`left_out.json`](demo/left_out.json): nine stories "from Turkey" were about the bird. Made by [`pick_stories.py`](../scripts/pick_stories.py)
- `snapshots/snap_v2.manifest.json`: the row counts that a rebuilt copy must match
- `reference/`: GDELT's event types and country codes
