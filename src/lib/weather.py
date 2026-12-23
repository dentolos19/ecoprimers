"""Current weather from OpenWeather. A failure only empties the weather section."""

import os
import time

import requests

from lib.log import log_error

FRESH_SECONDS = 600
# A failing API is asked again after a minute instead of slowing down every page.
RETRY_SECONDS = 60

# Anyone can open an event, so its place is asked about once per `FRESH_SECONDS` rather than on every visit.
_reports: dict[str, tuple[float, dict | None]] = {}


def current(location: str) -> dict | None:
    """Returns the temperature and a description for a place, or `None` when they are unavailable."""
    expires, report = _reports.get(location, (0.0, None))
    if time.monotonic() < expires:
        return report
    report = _fetch(location)
    fresh = FRESH_SECONDS if report else RETRY_SECONDS
    _reports[location] = (time.monotonic() + fresh, report)
    return report


def _fetch(location: str) -> dict | None:
    try:
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": location,
                "appid": os.environ.get("OPENWEATHER_API_KEY"),
                "units": "metric",
            },
            timeout=5,
        )
        if response.status_code == 404:
            # OpenWeather does not know the place.
            return None
        response.raise_for_status()
        data = response.json()
        return {
            "temperature": data["main"]["temp"],
            "description": data["weather"][0]["description"],
        }
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as error:
        log_error("weather_unavailable", error)
        return None
