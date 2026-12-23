"""Template filters for dates, numbers, and names."""

import re
from datetime import UTC, date, datetime

from flask import Flask

from utils import parse_date


def as_date(value: str | date | None) -> date | None:
    return parse_date(value) if isinstance(value, str) else value


def full_date(value: str | date | None) -> str:
    """Formats a date as `Sat, 2 Jan 2027`. Text that is not a date is shown as it is."""
    day = as_date(value)
    return f"{day:%a}, {day.day} {day:%b %Y}" if day else str(value or "")


def relative_time(value: datetime) -> str:
    """Says how long ago something happened, and gives the date after a week."""
    minutes = int((datetime.now(UTC) - value).total_seconds() // 60)
    if minutes < 1:
        return "Just now"
    if minutes < 60:
        return f"{minutes} min ago"
    if minutes < 24 * 60:
        return f"{minutes // 60} h ago"
    days = minutes // (24 * 60)
    if days < 7:
        return "Yesterday" if days == 1 else f"{days} days ago"
    return f"{value.day} {value:%b %Y}"


def number(value: int) -> str:
    return f"{value:,}"


def initials(name: str) -> str:
    """Returns the first letters of a name's first and last words."""
    words = name.split()
    return "".join(word[0] for word in (words[:1] + words[1:][-1:])).upper()


def plain_text(value: str) -> str:
    """Removes common inline Markdown syntax for single-line message previews. Output stays auto-escaped."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    # Markers only count at a word's edge, so `my_file_name` and `2 * 3 * 4` stay as written.
    text = re.sub(r"(?<!\w)(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", text)
    return " ".join(text.split())


def init(app: Flask) -> None:
    for name, function in {
        "as_date": as_date,
        "full_date": full_date,
        "initials": initials,
        "number": number,
        "plain_text": plain_text,
        "relative_time": relative_time,
    }.items():
        app.add_template_filter(function, name)
