# Building Regulations Assistant

Ask a question about England's building regulations and get the official pages that answer it.

The rules for building work in England are spread over 24 guides called Approved Documents: 1,625 pages of text, tables and drawings. People ask "how high should my balcony railing be?", while the guide says "guarding" and gives the height in a table. This project finds the right page anyway, and measures how often it does.

**Status:** the search and the written answers both work, and both have been measured. The answers have been measured over five full runs. The latest changes haven't been measured yet.

## How well it finds the right page

Each question was searched four ways. "Found" means every page the answer needs is among the first eight results. Eight is roughly what a model can be given to write an answer from.

| Search | Found, of 63 | At the very top | Typical time |
| --- | --- | --- | --- |
| By words | 44 | 26 | 0.05 s |
| By meaning | 51 | 27 | 0.02 s |
| Both together | 53 | 31 | 0.07 s |
| Both, then re-ordered by a second model | **54** | **36** | 1.1 s |

So 54 of 63 (86%) come back with everything the answer needs. Matching on meaning makes the biggest difference. The last step adds only one more, but puts the right one first more often, and takes most of the time.

The nine misses follow a pattern. Four questions need two pages and only one comes back. Most of the others use everyday words for something the guide names differently, such as "echo" for "reverberation", or have their answer in a table.

## How it works

1. **Read the guides.** Each PDF is read page by page. Tables stay in rows and columns, two-column pages are read in the right order, and the page number printed on the page is kept.
2. **Cut them into passages.** There are 4,122, and none runs over a page, so every result points at one page you can open.
3. **Search twice.** One search matches words and gives rare ones more weight (BM25, written in SQL). The other matches meaning, by comparing the question and each passage as lists of numbers (embeddings, stored with pgvector).
4. **Combine and re-order.** Passages near the top of either list move up (reciprocal rank fusion). A second model then reads the question beside each of the best 30 and puts them in final order (re-ranking).

Everything runs in one Postgres database and on an ordinary CPU. Both models are open and pinned to a fixed version.

Some fire safety pages change on 2 September 2029, and the guides print both versions. A search only sees the rules in force on the day you ask about, which is today unless you say otherwise.

## From pages to an answer

A language model (the Claude API) writes the answer, but only from the passages it is shown. The steps run in order with LangGraph:

1. **Plan.** The model turns the question into one to three searches in the guide's own wording, so "railing" becomes "guarding". A question about two things gets a search for each.
2. **Search,** as above.
3. **Write.** The model answers in short sentences. For each one it names the passage and copies the words that support it. If the passages don't answer the question, it says so.
4. **Check.** Ordinary code confirms that the copied words are in that passage, and that every figure in the sentence is there too.

If the passages don't cover the question, it is reworded and searched once more. If an answer fails the check, it is written once more, with a note of what was wrong. If the second try fails as well, the reply is "I can't answer that from the Approved Documents".

The check catches invented quotes and figures. It can't catch a real figure used for the wrong case, such as the row above in a table, which is why the answers are also marked against the test questions.

## How often the answers are right

The 80 open questions have been asked five times, with the smallest Claude model, Haiku. The version was changed after the first run and again after the second. The third version was run three times, to see how much the score moves by itself.

| | First version | Second | Third, run three times |
| --- | --- | --- | --- |
| Right figures or key words, and the right pages cited | 59 of 63 | 58 of 63 | 58, 58 and 59 of 63 |
| Said "I can't answer that" when the guides have no answer | 17 of 17 | 17 of 17 | 17 of 17 each time |
| **Right in all** | **76 of 80** | **75 of 80** | **75, 75 and 76 of 80** |

An answer costs about a seventh of a cent and typically takes 8 to 11 seconds.

So about 94% are right, and none of the changes has moved that. Fixing one mistake has tended to let in another. What went wrong with the third version:

- **The wrong kind of building.** Asked about "the wall of an extension", it gave the figure for offices and shops instead of homes, all three times. Asked about "my old windows", it did the same twice. The answers did say which buildings they were for.
- **Half an answer.** Once it answered only one part of a two-part question, without saying so. Twice it gave the figure for a fan that runs all the time, but not for an ordinary one.
- **No answer.** Twice it said the guides didn't cover something that was in front of it, and three times the check blocked its answer.

The current version assumes a home unless told otherwise, and says when part of a question has no answer. It hasn't been measured yet.

**What the score doesn't show.** Code does the marking. It checks figures, key words and pages, not whether a sentence is fair. Reading the answers turned up one in the second run that was marked right but was misleading. It said you can build over a drain only if the drain is on the sewer map. The guide says its rules apply to those drains, which isn't the same thing. The third version didn't repeat that, but took nine or ten sentences to answer.

**The marks were corrected after reading the answers.** As first marked, the runs scored 71, 74, 74, 73 and 75. Most of the corrections removed a detail that the question hadn't asked for, or accepted a second page that prints the same rule. One made a mark stricter, because it had accepted a figure for the wrong kind of building. The table uses the corrected marks for every run.

## The test questions

There are 120, in [`evals/questions.toml`](evals/questions.toml):

| Kind | Number | Where they come from |
| --- | --- | --- |
| Official | 60 | Published government question and answer papers, checked against the current guides |
| Drafted | 29 | Written for this project in everyday words |
| Two sources | 6 | Written for this project; the answer needs two different pages |
| No answer | 25 | Written for this project; the guides don't cover them, so the right reply is to say so |

Every answer lists the page that supports it. A third of each kind is locked: those questions are only used to check a finished version, never to improve it.

## Limits

- The figures above come from the questions used while building the search, so expect somewhat lower on new ones. The locked questions are there to measure that.
- About half the questions were written for this project rather than collected from real users.
- About 2% of the numbers in the guides are missing from the extracted text. Most of them are measurements inside drawings.
- This is not legal or building advice. Check the guide, and ask your building control body.

## Run it

You need Python 3.12 or later and Postgres 16 with the pgvector extension.

```sh
pip install -e ".[dev]"
export DATABASE_URL=postgresql://user:password@localhost/regs

regs fetch       # download the 24 guides and check they are the right edition
regs passages    # cut them into passages
regs load        # put them in Postgres, about four minutes
regs search "How high should the railing on my balcony be?"

python evals/search.py    # compare the four searches
python evals/answers.py --save answers.jsonl    # mark the written answers; paid, stops at $1
pytest
```

The reasons behind the main choices are in [DECISIONS.md](DECISIONS.md).

## Licence of the guides

The Approved Documents are Crown copyright and used under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). They are downloaded from GOV.UK and are not stored here.
