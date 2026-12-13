from sitwell_desktop.wellbeing import AdvicePresenter


def feed(presenter, value, start, stop):
    for tick in range(round(start*10), round(stop*10)+1):
        result = presenter.choose(value, tick/10)
    return result


def test_initial_text_is_immediate_and_current_text_has_four_second_minimum():
    p = AdvicePresenter()
    assert p.choose("A", 0) == "A"
    assert feed(p, "B", .1, 3.9) == "A"
    assert p.choose("B", 4) == "B"


def test_new_text_needs_continuous_one_and_half_seconds_after_minimum_dwell():
    p = AdvicePresenter()
    feed(p, "A", 0, 5)
    assert feed(p, "B", 5.1, 6.5) == "A"
    assert p.choose("B", 6.6) == "B"


def test_brief_loss_or_alternating_candidates_keep_readable_old_advice():
    p = AdvicePresenter()
    feed(p, "A", 0, 5)
    feed(p, "lost", 5.1, 5.8)
    assert p.choose("A", 5.9) == "A"
    for tick in range(60, 120):
        assert p.choose("B" if tick % 2 else "C", tick/10) == "A"
    assert feed(p, "B", 12, 13.5) == "B"


def test_long_frame_gap_does_not_count_as_stable_observation():
    p = AdvicePresenter()
    feed(p, "A", 0, 5)
    feed(p, "B", 5.1, 5.6)
    assert p.choose("B", 10) == "A"
    assert feed(p, "B", 10.1, 11.4) == "A"
    assert p.choose("B", 11.5) == "B"


def test_manual_change_and_rewind_reset_pending_candidates_immediately():
    p = AdvicePresenter()
    p.choose("A", 10)
    assert p.choose("B", 10.1, force=True) == "B"
    assert p.choose("C", 10.2) == "B"
    assert p.choose("D", 0) == "D"
