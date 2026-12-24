from flask import request

from lib import accounts, ai, limits
from lib.accounts import require_login
from lib.prompts import load
from main import app

PROMPT_LIMIT = 2000
# Each request resends the conversation, so only its recent part is used and paid for.
HISTORY_LIMIT = 20
ANSWER_LIMIT = 8000


@app.route("/api/chat", methods=["POST"])
@require_login
def api_chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Expected a JSON object"}, 400
    prompt = data.get("prompt")
    history = data.get("history")
    if (
        not isinstance(prompt, str)
        or not prompt.strip()
        or not isinstance(history, list)
    ):
        return {"error": "Invalid prompt or history"}, 400
    if len(prompt) > PROMPT_LIMIT:
        return {"error": f"Messages are limited to {PROMPT_LIMIT} characters"}, 400
    history = history[-HISTORY_LIMIT:]
    if any(
        not isinstance(message, dict)
        or message.get("role") not in {"bot", "user"}
        or not isinstance(message.get("content"), str)
        or len(message["content"]) > ANSWER_LIMIT
        for message in history
    ):
        return {"error": "Invalid message in history"}, 400

    if not limits.check_ai(accounts.require_user().id):
        return {"error": "Too many messages. Wait a minute and try again."}, 429

    lines = [load("customer-service")]
    lines += [f"{message['role']}: {message['content']}" for message in history]
    lines.append(f"user (current prompt): {prompt}")

    try:
        return {"response": ai.generate_text("\n".join(lines) + "\n")}
    except ai.AIUnavailable:
        return {"error": "Eco Bot is unavailable. Please try again."}, 503
