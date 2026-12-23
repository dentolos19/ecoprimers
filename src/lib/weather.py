"""Current weather from OpenWeather. A failure only empties the weather section."""

import os

import requests

from lib.log import log_error


def current(location: str) -> dict | None:
    """Returns the temperature and a description for a place, or `None` when they are unavailable."""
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
