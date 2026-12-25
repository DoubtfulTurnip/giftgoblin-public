import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))


def test_birthday_setup_nudge_runs_once_a_month():
    import tasks

    schedule = tasks.app.conf.beat_schedule["send-birthday-setup-prompts"]["schedule"]
    assert schedule.day_of_month == {1}
    assert schedule.day_of_week == set(range(7))


def test_birthday_reminders_go_out_one_week_ahead_only():
    import tasks

    assert tasks.BIRTHDAY_REMINDER_DAYS == 7
