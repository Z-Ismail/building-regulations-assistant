# Decisions

- **Documents:** the 24 current Approved Documents, each pinned by its hash, because the merged PDF on GOV.UK dates from October 2024 and parts of it have changed.
- **Official question papers:** kept out of the search and used only for testing, because otherwise the assistant could copy its answers from them.
- **Passages:** one passage never crosses a page, because every citation should open at one page a reader can check. A rule that runs over a page is cut in two.
- **Page numbers:** the number printed on the page is kept beside the PDF's own count, because the two can differ by ten or more.
- **Dates:** a search only sees rules in force on the day asked about, because the fire safety guides print pages for two different periods.
- **Word search:** BM25 written in SQL, because Postgres's own ranking ignores how rare a word is. It found 44 of 63 answers, against 23.
- **Vector index:** none, because comparing a question with all 4,122 passages takes about 20 ms and an index could miss some.
- **Models:** small open ones that run on an ordinary CPU, because searches then cost nothing and give the same result each time.
- **Test questions:** 40 of the 120 are locked and only used to check a finished version, because tuning on every question would flatter the result.
- **Contradictions:** official answers that no longer match the current guide were dropped, because the guide is the rule.
- **Re-ranking model:** the smaller of two, because the larger found 55 of 63 answers against 54 and took nearly twice as long.
- **Embedding model:** the smallest of its family, because the next size up found 55 answers against 53 before re-ranking, too close to call on 63 questions, and took several times longer to load.
- **Checking answers:** code compares every quote and figure with the cited passage, because a model asked to check itself can make the same mistake twice.
- **One retry:** a question with no answer is searched for once more, and an answer that fails the check is written once more. After that it is refused, because no answer is better than a wrong one about safety.
- **Language model:** kept in one small file behind a single method, so that another can be swapped in and marked on the same questions.
- **Spending:** every run has a budget in dollars and stops when it is reached, because a loop with a mistake in it could otherwise keep paying.
- **Long tables:** cut up for searching but shown to the model whole, because half a table hid the row that one answer needed.
- **Marking:** a mark covers only what the question asks, because demanding extra details had failed four complete answers.
