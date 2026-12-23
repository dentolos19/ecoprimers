"""Environmental news from NewsAPI. A failure only empties the news section."""

import os
import time

import requests

from lib.log import log_error
from utils import is_web_url

URL = "https://newsapi.org/v2/everything"
QUERY = {
    "q": "(climate change OR global warming OR environmental OR sustainability OR "
    "renewable energy OR pollution OR biodiversity OR conservation OR "
    "carbon emissions OR green energy) "
    "-pope -sex -hospital -death -violence -war -sport -game",
    "language": "en",
    "sortBy": "publishedAt",
    "pageSize": 12,
    "domains": "reuters.com,theguardian.com,bbc.com,nationalgeographic.com,"
    "scientificamerican.com,nature.com,sciencedaily.com,"
    "theconversation.com,sciencenews.org",
}
FRESH_SECONDS = 600
# A failing API is asked again after a minute instead of slowing down every page.
RETRY_SECONDS = 60

_articles: list[dict[str, str | None]] = []
_expires = 0.0


def _article(item: dict) -> dict[str, str | None]:
    image = item.get("urlToImage")
    return {
        "url": item["url"],
        "title": item.get("title") or "Untitled",
        "description": item.get("description") or "",
        "image": image if is_web_url(image) else None,
        "source": (item.get("source") or {}).get("name") or "Unknown Source",
        "date": (item.get("publishedAt") or "").split("T")[0],
    }


def latest() -> list[dict[str, str | None]]:
    """Returns up to 12 recent articles, or none while NewsAPI is unavailable."""
    global _articles, _expires
    if time.monotonic() < _expires:
        return _articles
    try:
        response = requests.get(
            URL,
            params=QUERY,
            headers={"X-Api-Key": os.environ.get("NEWS_API_KEY", "")},
            timeout=5,
        )
        response.raise_for_status()
        _articles = [
            _article(item)
            for item in response.json()["articles"]
            if is_web_url(item.get("url"))
        ]
        _expires = time.monotonic() + FRESH_SECONDS
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as error:
        log_error("news_unavailable", error)
        _expires = time.monotonic() + RETRY_SECONDS
    return _articles
