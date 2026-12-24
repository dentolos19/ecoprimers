from datetime import datetime
from typing import Any

from sqlalchemy import func

from lib import accounts, ai, clock, limits
from lib.accounts import require_admin
from lib.database import sql
from lib.models import Event, EventAttendee, Post, Product, Transaction, User
from lib.prompts import load
from main import app


def complete_months(
    counts: dict[str, int], now: datetime
) -> list[dict[str, str | int]]:
    current = now.year * 12 + now.month - 1
    result = []
    for offset in range(5, -1, -1):
        year, month = divmod(current - offset, 12)
        label = f"{year:04d}-{month + 1:02d}"
        result.append({"month": label, "count": counts.get(label, 0)})
    return result


def monthly_counts(model: Any, now: datetime) -> list[dict[str, str | int]]:
    """Counts the rows created in each of the last six months, in Singapore time."""
    year, month = divmod(now.year * 12 + now.month - 1 - 5, 12)
    label = func.strftime("%Y-%m", model.created_at, "+8 hours")
    rows = (
        sql.session.query(label, func.count(model.id))
        .filter(
            model.created_at >= datetime(year, month + 1, 1, tzinfo=clock.SINGAPORE)
        )
        .group_by(label)
        .all()
    )
    return complete_months({month: count for month, count in rows}, now)


def analyze() -> dict[str, Any]:
    now = clock.now()
    return {
        "totalUsers": sql.session.query(func.count(User.id)).scalar(),
        "totalEvents": sql.session.query(func.count(Event.id)).scalar(),
        "totalPosts": sql.session.query(func.count(Post.id)).scalar(),
        "totalProducts": sql.session.query(func.count(Product.id)).scalar(),
        "monthlyUsers": monthly_counts(User, now),
        "monthlySignups": monthly_counts(EventAttendee, now),
        "monthlyTransactions": monthly_counts(Transaction, now),
    }


@app.route("/api/analysis")
@require_admin
def api_analysis():
    return analyze()


@app.route("/api/analysis/recommendations", methods=["POST"])
@require_admin
def api_analysis_recommend():
    if not limits.check_ai(accounts.require_user().id):
        return {"error": "Too many requests. Wait a minute and try again."}, 429

    prompt = load("generate-recommendations").format(content=analyze())
    try:
        return {"response": ai.generate_text(prompt)}
    except ai.AIUnavailable:
        return {"error": "Recommendations are unavailable. Please try again."}, 503
