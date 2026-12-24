"""Singapore time, which every date in the app uses. Timestamps are still stored in UTC."""

from datetime import date, datetime, timedelta, timezone

# Singapore stays on UTC+8 year-round, so a fixed offset avoids depending on tzdata in Workers.
SINGAPORE = timezone(timedelta(hours=8))


def now() -> datetime:
    return datetime.now(SINGAPORE)


def today() -> date:
    return now().date()


def local(value: datetime) -> datetime:
    """Moves a stored timestamp to Singapore time."""
    return value.astimezone(SINGAPORE)
