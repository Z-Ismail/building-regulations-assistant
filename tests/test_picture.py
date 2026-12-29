from regs.picture import boxes


class Page:
    """Words on a page 200 wide, each written as (text, left, line)."""

    width = 200

    def __init__(self, *words):
        self.words = [
            {"text": t, "x0": x, "x1": x + 20, "top": line * 12, "bottom": line * 12 + 10}
            for t, x, line in words
        ]

    def extract_words(self, use_text_flow=False):
        return self.words


def test_the_quote_gets_a_box_on_each_line():
    page = Page(("Provide", 0, 0), ("a", 30, 0), ("handrail.", 0, 1), ("Ramps", 0, 2))
    assert boxes(page, "provide a handrail") == [(-1, -1, 51, 11), (-1, 11, 21, 23)]


def test_a_quote_down_one_column_is_found():
    page = Page(("Sockets", 0, 0), ("Other", 120, 0), ("not here", 0, 1), ("words", 120, 1))
    assert len(boxes(page, "Sockets not here")) == 2


def test_a_quote_that_is_not_there_gets_no_box():
    assert boxes(Page(("Ramps", 0, 0)), "handrail") == boxes(Page(("Ramps", 0, 0)), "") == []
