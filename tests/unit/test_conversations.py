"""When Tell Koach resumes a conversation, and new conversations' titles (T81)."""

from datetime import UTC, datetime, timedelta

from koach.domain.conversations import resumes, title_from

NOW = datetime(2026, 12, 2, 21, 14, tzinfo=UTC)


def test_a_conversation_resumes_under_two_hours_and_not_at_two():
    assert resumes(NOW - timedelta(hours=1), NOW)
    assert resumes(NOW - timedelta(hours=1, minutes=59, seconds=59), NOW)
    assert not resumes(NOW - timedelta(hours=2), NOW)
    assert not resumes(NOW - timedelta(hours=3), NOW)
    assert not resumes(None, NOW)


def test_a_title_is_the_first_message_cut_at_a_word():
    assert title_from("  Did workout A\nas planned  ") == "Did workout A as planned"
    long = (
        "Did workout A as planned, except only 4 on the last squat set, "
        "and bench went 10, 9, 8"
    )
    title = title_from(long)
    assert title == "Did workout A as planned, except only 4 on the last squat…"
    assert len(title) <= 60


def test_a_message_of_photos_only_is_named_by_them():
    assert title_from("", 1) == "A photo"
    assert title_from(None, 3) == "3 photos"
    assert title_from("", 0) == "New conversation"
