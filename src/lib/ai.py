"""Text and image requests to OpenRouter."""

import base64
import json
import os
from typing import Any

from lib.log import log_error


class AIUnavailable(Exception):
    """OpenRouter failed or answered with something unusable."""


_client: Any = None


def _get_client() -> Any:
    global _client

    if _client is None:
        from openai import OpenAI

        headers = {
            "HTTP-Referer": os.environ.get("OPENROUTER_REFERER"),
            "X-OpenRouter-Title": os.environ.get("OPENROUTER_TITLE"),
        }
        _client = OpenAI(
            api_key=os.environ.get("OPENROUTER_API_KEY"),
            base_url="https://openrouter.ai/api/v1",
            default_headers={name: value for name, value in headers.items() if value},
            timeout=45,
            max_retries=1,
        )
    return _client


def _complete(content: str | list[dict[str, Any]], **options: Any) -> str:
    from openai import OpenAIError

    try:
        response = _get_client().chat.completions.create(
            model=os.environ.get("OPENROUTER_MODEL"),
            messages=[{"role": "user", "content": content}],
            **options,
        )
        text = response.choices[0].message.content
    except (OpenAIError, AttributeError, IndexError, TypeError) as error:
        log_error("ai_unavailable", error, status=getattr(error, "status_code", None))
        raise AIUnavailable from error
    if not text or not text.strip():
        log_error("ai_empty_answer")
        raise AIUnavailable
    return text.strip()


def generate_text(prompt: str) -> str:
    return _complete(prompt)


def analyze_image(prompt: str, image: bytes, content_type: str) -> dict[str, Any]:
    """Asks about an image and returns the model's JSON object."""
    url = f"data:{content_type};base64,{base64.b64encode(image).decode()}"
    text = _complete(
        [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": url}},
        ],
        response_format={"type": "json_object"},
    )
    try:
        answer = json.loads(text)
    except ValueError as error:
        log_error("ai_invalid_answer", error)
        raise AIUnavailable from error
    if not isinstance(answer, dict):
        log_error("ai_invalid_answer")
        raise AIUnavailable
    return answer
