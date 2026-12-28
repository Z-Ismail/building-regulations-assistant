from regs.extract import Page, _fill_labels, _in_reading_order, _lines
from regs.repair import Repairer


def word(text, x, top, width=60, size=10):
    return {
        "text": text, "x0": x, "x1": x + width, "top": top, "bottom": top + size,
        "size": size, "fontname": "Frutiger", "upright": True,
    }  # fmt: skip


def test_two_columns_are_read_one_after_the_other():
    words = [word("left-1", 50, 100), word("right-1", 320, 100)]
    words += [word("left-2", 50, 115), word("right-2", 320, 115)]
    lines = _in_reading_order(_lines(words), 300, [])
    assert [x.text for x in lines] == ["left-1", "left-2", "right-1", "right-2"]


def test_printed_page_numbers_fill_the_gaps():
    pages = [Page(n, label, "") for n, label in [(10, "1"), (11, ""), (12, "3"), (13, "4")]]
    _fill_labels(pages)
    assert [p.label for p in pages] == ["1", "2", "3", "4"]


def test_lost_letters_come_back_only_when_the_word_is_known():
    repair = Repairer(["the floor and the fire are notified"] * 5)
    assert repair("notifed foor of the fre") == "notified floor of the fire"
    assert repair("a fan and a felt") == "a fan and a felt"
