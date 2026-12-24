"""Values read from forms and links."""

from datetime import date

from flask import request

from lib import clock


def text_field(name: str, limit: int) -> str:
    """Returns a trimmed form field, cut to `limit` characters, or an empty string when it is missing."""
    return request.form.get(name, "").strip()[:limit]


def parse_date(value: str | None) -> date | None:
    """Reads a date from a form or link, or returns `None` when it is not one."""
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


def birthday_field() -> str:
    """Returns the form's optional birthday, or an empty string when it is not a past date."""
    birthday = parse_date(text_field("birthday", 10))
    return birthday.isoformat() if birthday and birthday <= clock.today() else ""
