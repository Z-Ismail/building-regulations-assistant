from regs.extract import Line, Page
from regs.passages import MAX_WORDS, build
from regs.sources import Document, documents

DOC = Document("X", "Test", "2020", 1, 1, "", "")
FILLER = "and enough other words to be worth keeping as a passage of its own here"


def page(*lines, number=1, **more):
    made = [Line(t, size, bold, 50, 60 + i * 12) for i, (t, size, bold) in enumerate(lines)]
    return Page(number, str(number), "", made, **more)


def body(text):
    return (f"{text} {FILLER}", 10, False)


def test_a_passage_knows_its_page_paragraph_and_heading():
    [passage] = build(DOC, [page(("Handrails", 14, True), body("1.34 Provide a handrail"))])
    assert (passage.page, passage.refs, passage.heading) == ("1", ["1.34"], "Handrails")


def test_a_passage_never_crosses_a_page():
    pages = [page(body("1.1 First"), number=1), page(body("carried on"), number=2)]
    first, second = build(DOC, pages)
    assert (first.pdf_page, second.pdf_page) == (1, 2)
    assert second.refs == ["1.1 continued"]


def test_a_table_is_kept_apart_from_the_text_above_it():
    rows = [("Stairs | 900 mm", 9, False), ("Balcony, external | 1100 mm", 9, False)]
    made = page(
        body("3.2 Heights are in Table 3.1."), ("Table 3.1 Guarding heights", 10, True), *rows
    )
    text, table = build(DOC, [made])
    assert table.kind == "table" and table.refs == ["Table 3.1"]
    assert "Balcony, external | 1100 mm" in table.text and "1100" not in text.text


def test_long_text_is_split():
    made = page(*[(f"{FILLER} {FILLER}", 10, False)] * 40)
    parts = build(DOC, [made])
    assert len(parts) > 1 and max(len(p.text.split()) for p in parts) <= MAX_WORDS


def test_a_passage_keeps_the_section_it_is_in():
    pages = [
        page(
            ("Section 2: Category 2", 24, True),
            ("homes", 24, True),
            ("Section 2A: Approach", 18, True),
            body("2.1 First"),
            number=1,
        ),
        page(("Bathrooms", 14, True), body("2.2 Second"), number=2),
        page(("Appendix A: Terms", 24, True), body("Words used here"), number=3),
    ]
    first, second, third = build(DOC, pages)
    assert first.heading == "Section 2: Category 2 homes Section 2A: Approach"
    assert second.heading == "Section 2: Category 2 homes > Bathrooms"
    assert third.heading == "Appendix A: Terms"


def test_dates_on_the_page_reach_the_passage():
    made = page(body("5.1 Old rule"), effective_until="1 September 2029")
    [passage] = build(DOC, [made])
    assert passage.effective_until == "2029-09-01"


def test_every_document_is_listed_once_and_pinned():
    docs = documents()
    assert len({d.code for d in docs}) == len(docs) == 24
    assert all(len(d.sha256) == 64 and d.url.startswith("https://") for d in docs)
