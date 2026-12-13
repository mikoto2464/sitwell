from sitwell_desktop.posture.engine import Decision
from sitwell_desktop.wellbeing import Reminder, posture_advice


def test_reminder_notifies_once_until_acknowledged_or_snoozed():
    reminder = Reminder(30)
    reminder.restart(100)
    assert not reminder.tick(1899.99)
    assert reminder.tick(1900)
    assert reminder.due
    assert not reminder.tick(9000)
    reminder.restart(9000)
    assert not reminder.due
    assert reminder.remaining(9000) == 1800


def test_snooze_uses_five_minutes_and_disabled_reminder_stays_quiet():
    reminder = Reminder(30)
    reminder.restart(0)
    reminder.tick(1800)
    reminder.snooze(1805)
    assert not reminder.due
    assert not reminder.tick(2104.99)
    assert reminder.tick(2105)
    reminder.configure(45, False, 2200)
    assert reminder.deadline is None and not reminder.due
    assert not reminder.tick(100000)
    reminder.configure(45, True, 100000)
    assert reminder.remaining(100000) == 2700


def test_advice_follows_observed_changes_but_is_not_a_health_verdict():
    decision = Decision("deviating", "", "", reasons=["change"], metrics={"condition_head_shift": 1})
    title, body, steps = posture_advice(decision)
    assert "双肩" in title and "正前方" in steps[0]
    held = Decision("holding", "", "", reasons=["change"])
    assert "稍等" in posture_advice(held)[0]
    assert posture_advice(Decision("tracking", "", ""))[2] == ()


def test_mirror_keeps_a_fired_period_due_and_resets_on_a_new_period():
    reminder = Reminder(30)
    reminder.restart(0)
    assert reminder.tick(1800) and reminder.fired_deadline == 1800
    # Server deadline for the same period, off by clock skew: stays due, never refires.
    assert not reminder.mirror(30, True, 1820, 0, 1830)
    assert reminder.due and not reminder.tick(1840)
    # Server deadline still in the past (nobody confirmed): stays due.
    reminder.mirror(30, True, 1500, 0, 1850)
    assert reminder.due
    # A phone confirmation moved the period into the future: re-armed, fires once later.
    assert reminder.mirror(30, True, 1850 + 1800, 2150, 1850)
    assert not reminder.due and reminder.confirmation_remaining(1850) == 300
    assert not reminder.tick(3600) and reminder.tick(3650)
    reminder.mirror(30, False, None, 0, 3700)
    assert reminder.deadline is None and not reminder.due and not reminder.tick(99999)
