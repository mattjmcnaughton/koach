"""Conversations: when Tell Koach resumes one, and what a new one is called (T81).

Core refactor plan 4.2 and ADR 0017. Pure rules: no database, HTTP or model.
"""

from datetime import datetime, timedelta

# Tell Koach resumes the newest conversation the person started while its last
# Turn is younger than this; otherwise the next message starts a new one.
RESUME_WITHIN = timedelta(hours=2)
REPLY_TIMEOUT = timedelta(seconds=120)
# A reply still `running` this long after it started died with its process.
STALE_AFTER = REPLY_TIMEOUT + timedelta(seconds=30)
TITLE_MAX = 60


def resumes(last_turn_at: datetime | None, now: datetime) -> bool:
    """Whether a conversation whose newest Turn started then is still current.

    Under two hours resumes; two hours or more starts afresh. One with no Turn
    yet never resumes: it holds nothing to continue.
    """
    return last_turn_at is not None and now - last_turn_at < RESUME_WITHIN


def title_from(text: str | None, photo_count: int = 0) -> str:
    """A conversation's title from its first message: its opening words.

    At most `TITLE_MAX` characters, cut at a word with an ellipsis, on one
    line. A message of photos only is named by them.
    """
    words = " ".join((text or "").split())
    if not words:
        if photo_count > 1:
            return f"{photo_count} photos"
        return "A photo" if photo_count == 1 else "New conversation"
    if len(words) <= TITLE_MAX:
        return words
    cut = words[: TITLE_MAX - 1]
    if " " in cut:
        cut = cut[: cut.rindex(" ")]
    return f"{cut.rstrip(' ,.;:-')}…"
