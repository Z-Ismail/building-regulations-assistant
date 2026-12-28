# Building Regulations Assistant

Ask a question about England's building regulations and get the official pages that answer it.

The rules for building work in England are spread over 24 guides called Approved Documents: 1,625 pages of text, tables and drawings. People ask "how high should my balcony railing be?", while the guide says "guarding" and gives the height in a table. This project finds the right page anyway, and measures how often it does.

**Status:** the search works and is tested. The step that writes answers is built and tested with made-up replies, but hasn't been measured with a real language model yet.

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

If step 3 or 4 fails, the question is reworded and searched once more. If that fails as well, the reply is "I can't answer that from the Approved Documents".

The check catches invented quotes and figures. It can't catch a real figure used for the wrong case, such as the row above in a table, which is why the answers are also marked against the test questions.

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
