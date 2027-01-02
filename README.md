# AI Building Regulations Assistant

Ask a question about England's building regulations and get the official pages that answer it.

The rules for building work in England are spread over 24 guides called Approved Documents: 1,625 pages of text, tables and drawings. People ask "how high should my balcony railing be?", while the guide says "guarding" and gives the height in a table. This project finds the right page anyway, and measures how often it does.

**Status:** the search and the written answers both work, and both have been measured. The answers have been measured over nine full runs. The latest changes haven't been measured with the language model yet.

![A house at night, built out of every page of the official guides, under a box that asks what you want to build.](docs/house.png)

The house is built of all 1,625 pages of the 24 guides, one rectangle for each. Ask a question and the pages that came close stay lit, then the ones that were read. The page with the answer comes off the house, with the words marked.

![A question about how close a socket can be to a bath. The answer, 3m, is beside the page of the guide it came from, with the same words marked in yellow.](docs/page.png)

## How well it finds the right page

Each question was searched four ways. "Found" means every page the answer needs is among the first eight results. Eight is roughly what a model can be given to write an answer from.

| Search | Found, of 63 | At the very top | Typical time |
| --- | --- | --- | --- |
| By words | 47 | 30 | 0.07 s |
| By meaning | 51 | 31 | 0.02 s |
| Both together | 52 | 36 | 0.1 s |
| Both, then re-ordered by a second model | **54** | **43** | 1.3 s |

So 54 of 63 (86%) come back with everything the answer needs. The last step adds only two more, but puts the right one first more often, and takes most of the time.

Each passage is searched together with the title of the section it comes from, such as "Category 3: Wheelchair user dwellings". Adding that put the right page at the very top for 43 questions instead of 38, because the same guide often has a similar rule for each kind of home.

The nine misses follow a pattern. Four questions need two pages and only one comes back. Most of the others use everyday words for something the guide names differently, such as "echo" for "reverberation", or have their answer in a table.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/architecture-dark.png">
  <img src="docs/architecture-light.png" alt="The 24 guides are cut into passages and loaded into Postgres. A question goes through FastAPI to LangGraph, which searches Postgres and re-orders the results with a small local model. The Claude API drafts an answer from those passages, and code checks every quote and figure before it is shown. Test questions are asked the same way and marked by code.">
</picture>

1. The 24 guides are read, cut into passages and loaded into Postgres.
2. A question comes in through the web page.
3. Postgres searches by words and by meaning, and a small local model re-orders the best 30.
4. A language model drafts an answer from those passages only.
5. Code checks every quote and figure against the passages before the answer is shown.
6. The test questions go through the same steps, and code marks the replies.

## How the search works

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
4. **Check.** Ordinary code confirms that the copied words are in that passage, and that every figure is in a passage the answer cites.

If the passages don't cover the question, it is reworded and searched once more. If an answer fails the check, it is written once more, with a note of what was wrong. If the second try fails as well, the reply is "I can't answer that from the Approved Documents".

The check catches invented quotes and figures. It can't catch a real figure used for the wrong case, such as the row above in a table, which is why the answers are also marked against the test questions.

## How often the answers are right

The 80 open questions have been asked nine times. Most runs used the smallest Claude model, Haiku. The last used a larger one, Sonnet, on the same version.

| Version | Model | Runs | Right, of 80 | Right as first marked |
| --- | --- | --- | --- | --- |
| First | Haiku | 1 | 76 | 71 |
| Second | Haiku | 1 | 75 | 74 |
| Third | Haiku | 3 | 75, 75, 76 | 74, 73, 75 |
| **Fourth** | **Haiku** | **3** | **80, 78, 76** | **79, 75, 76** |
| Fourth | Sonnet | 1 | 79 | 76 |

**Read the last column too.** The marks were corrected after reading the answers that lost them. That is fair to each answer, but it can only find marks that were too harsh, so the corrected scores lean high. For example, a mark had wanted "0.33m2" and refused "0.33 square metres". The true figure for this version is probably between the two columns: 77 to 78 out of 80 on average. New questions will be harder.

| | Haiku | Sonnet |
| --- | --- | --- |
| Cost of an answer | $0.0014 | $0.0227 |
| Typical time | 8.4 to 9.0 s | 8.6 s |
| Said "I can't answer that" when the guides have no answer | 17 of 17, every run | 16 of 17 |

**Haiku is the default.** Sonnet costs 16 times as much for a score within Haiku's range. Its answers do read better: they are clearer about conditions, and say more often what the guides leave open. With only one run, a small advantage can't be ruled out.

**What made the difference.** The same version can score four apart by luck alone, so one run says little. The clearest gain came from the fourth version assuming that a question is about a home. Before that, it answered "how well insulated must the wall of an extension be?" with the figure for offices and shops, three times out of three.

**What still goes wrong:**

- **The right rule for the wrong kind of home.** It once gave the bedroom space for a wheelchair user's home when asked about an ordinary accessible one.
- **A correct answer blocked by the check,** three times in the last three Haiku runs, because a sentence compared figures from two pages but cited one.
- **A half-related answer.** Asked how to get rid of Japanese knotweed, which the guides don't cover, Sonnet gave the general rule about plant roots.

The first two have since been changed: passages now carry their section's title, and a sentence may use figures from any page the answer cites. That is tested, but not yet measured with the language model.

**What the score doesn't show.** Code does the marking. It checks figures, key words and pages, not whether a sentence is fair. Reading the answers turned up one, from the second version, that was marked right but was misleading. It said you can build over a drain only if the drain is on the sewer map. The guide says its rules apply to those drains, which isn't the same thing.

## Running it for other people

**[Open the page](https://building-regs.orangeforest-d14189d6.uksouth.azurecontainerapps.io)**. It runs on Azure and is designed to stay within the free allowance. It sleeps when nobody is using it, so the first visit takes about 25 seconds to load.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/release-dark.png">
  <img src="docs/release-light.png" alt="A push to main starts GitHub Actions, which builds the app and its database, scans and starts them, and asks the 63 questions. A release that passes goes to the image store. Terraform starts it on Azure, tries it and then sends visitors to it. Visitors reach the live release, which searches the Postgres packed with it. The last release is kept to go back to, Azure Monitor records times and counts, and a check every six hours can pause the page.">
</picture>

1. A push to main starts a release. The code's own tests run alongside.
2. The app and its database are built, scanned for known security holes, started, and asked the 63 questions.
3. If search is at least as good as in the last release, both are stored.
4. Terraform starts the new release beside the old one and tries it. Only then does it send visitors over.
5. A visitor wakes the page if it is asleep. The app and its Postgres run together as one copy.
6. To undo a release, visitors are sent back to the last one. Nothing is rebuilt. It took 91 seconds when tested.
7. Times and counts are logged, never the questions people type.
8. Every six hours a check adds up the time awake, and pauses the page before the free hours run out.

- **One release.** The app, its search models and a read-only database with the index inside are built and tested together, so undoing a release undoes all of them.
- **A worse search is refused.** Each release has to match the last one on the 63 open questions before it can go out.
- **It keeps working when part of it fails.** If the re-ranking model breaks or is too busy, people get the simpler search in the table above.
- **It is built not to run up a bill.** The page sleeps when nobody is using it, and is paused before the month's free hours run out.

One copy was tested with one processor and 2 GB of memory, the size that is free, on the open questions:

| Visitors asking at once | Typical wait | Longest wait | Turned away |
| --- | --- | --- | --- |
| 1 | 2.5 s | 3.1 s | 0 of 12 |
| 4 | 3.6 s | 4.6 s | 0 of 12 |
| 8 | 4.1 s | 9.2 s | 0 of 24 |
| 16 | 8.2 s | 13.0 s | 0 of 48 |

Re-ranking takes most of the time, and only one runs at once. When it is busy, others get the simpler search, so the wait grows slowly. Past about 16 at once, some would be asked to try again. A second copy would double what it can serve, and use the free hours twice as fast. These figures come from a development machine, not from Azure.

[infra/README.md](infra/README.md) explains how it is set up and what keeps it free.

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

You need Python 3.12 or later and Postgres 16 or 17 with the pgvector extension.

```sh
pip install -e ".[dev]"
export DATABASE_URL=postgresql://user:password@localhost/regs

regs fetch       # download the 24 guides and check they are the right edition
regs passages    # cut them into passages
regs wall        # draw every page small, for the house
regs load        # put them in Postgres, about four minutes
regs search "How high should the railing on my balcony be?"

regs serve       # the web page, at http://localhost:8000

python evals/search.py    # compare the four searches
python evals/load.py http://localhost:8000    # how many visitors it can serve
python evals/answers.py --save answers.jsonl    # mark the written answers; paid, stops at $1
pytest
```

`regs serve` is free. It answers the nine questions listed on the page from saved replies, and shows the pages the search finds for any other. The search, the check and the marked pages are real. To have new answers written, sign in to the Claude API and run `regs serve --model haiku --budget 1`. It stops when it has spent that many dollars.

The reasons behind the main choices are in [DECISIONS.md](DECISIONS.md).

## Licence

The code is under the [MIT licence](LICENSE). These parts keep their own:

- **The search models:** [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT) and [ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) (Apache 2.0).
- **The web page:** three.js (MIT) and the Inter typeface (SIL Open Font License), with their licences beside them.
- **The guides,** as below.

The Approved Documents are Crown copyright and used under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). They are downloaded from GOV.UK and are not stored here.
