from regs.facts import contains, numbers, plain, quoted


def test_the_same_length_written_two_ways_is_the_same():
    assert plain("1.1 m") == plain("1,100mm") == "1100mm"
    assert contains("It should be 1.1 metres high", "1100mm")


def test_areas_and_rates_are_left_alone():
    assert "0.33 m2" in plain("at least 0.33 m2")
    assert contains("at least 0.33 square metres", "0.33m2")
    assert "8 m/s" in plain("8 m/s")


def test_a_number_inside_a_longer_one_does_not_count():
    assert not contains("150mm", "15")
    assert not contains("0.18", "18")
    assert not contains("15.5", "15")
    assert contains("15 litres per second.", "15")
    assert contains("45dB", "45")


def test_any_of_several_wordings_will_do():
    assert contains("You don't have to.", "no obligation|don't have to")
    assert not contains("You must.", "no obligation|don't have to")


def test_numbers_attached_to_letters_are_not_figures():
    assert numbers("At least 45dB, E30 rated, m2") >= {"45"}


def test_each_half_of_a_size_can_be_found():
    for size in ("500x700", "500mm x 700mm", "0.5m × 0.7m", "500 by 700mm"):
        assert contains(f"The toilet is {size}.", "500") and contains(f"It is {size}.", "700")


def test_a_quote_may_run_down_a_column_but_not_jump_between_them():
    page = (
        "Changes to | Sockets should not\nexisting circuits | be within 3m of a\nneed notice | bath"
    )
    assert quoted(page, "Sockets should not be within 3m of a bath")
    assert quoted(page, "Changes to existing circuits need notice")
    assert not quoted(page, "Sockets should not need notice")
    assert not quoted(page, "existing circuits be within 3m of a bath")


def test_a_quote_survives_table_bars_and_line_breaks():
    page = "External balconies | 1100mm\n(and roof edges)"
    assert quoted(page, "External balconies 1100mm (and roof edges)")
    assert quoted(page, "external balconies ... roof edges")
    assert not quoted(page, "roof edges ... external balconies")
    assert not quoted(page, "External balconies 900mm")
    assert not quoted(page, "...")
