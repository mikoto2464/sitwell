from sitwell_desktop.wellbeing import Reminder, posture_advice
from sitwell_desktop.posture.engine import Decision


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
