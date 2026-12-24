"""The home page, the news, and the smaller pages beside them."""

from decimal import Decimal, InvalidOperation

from flask import flash, redirect, render_template, request, session, url_for

from lib import accounts, news
from lib.accounts import require_login
from lib.database import sql
from lib.http import redirect_back
from lib.models import Event, EventAttendee, Task
from main import app
from routes.engagement import next_reward, tasks_rewarded_today
from routes.events import today, upcoming_events


@app.route("/")
@app.route("/home")
def home():
    user = accounts.current_user()
    page = {
        "articles": news.latest()[:3],
        "events": upcoming_events(3),
        "tasks": sql.session.query(Task).order_by(Task.name).limit(4).all(),
    }
    if user is None:
        return render_template("home.html", **page)

    return render_template(
        "home-member.html",
        user=user,
        attending=sql.session.query(Event)
        .join(EventAttendee, EventAttendee.event_id == Event.id)
        .filter(EventAttendee.user_id == user.id, Event.date >= today())
        .order_by(Event.date)
        .all(),
        goal=next_reward(user.points),
        rewarded=tasks_rewarded_today(user.id),
        **page,
    )


@app.route("/news", endpoint="news")
def news_page():
    return render_template("news.html", articles=news.latest())


@app.route("/donation", methods=["GET", "POST"])
@require_login
def donation():
    if request.method == "POST":
        try:
            amount = Decimal(request.form["amount"]).quantize(Decimal("0.01"))
            if amount < Decimal("0.50"):
                flash("Donation amount must be at least S$0.50.", "danger")
                return redirect(url_for("donation"))
        except (InvalidOperation, KeyError):
            flash("Enter a valid donation amount.", "danger")
            return redirect(url_for("donation"))

        if amount > Decimal("999999.00"):
            flash("Donation amount must not exceed S$999,999.00.", "danger")
            return redirect(url_for("donation"))

        flash(
            f"Thank you for offering S${amount:,.2f}! This is a concept app, so nothing was charged.",
            "success",
        )
        return redirect(url_for("donation"))

    return render_template("donation.html")


@app.route("/functions/darkmode", methods=["POST"])
def toggle_dark_mode():
    session["dark_mode"] = request.form.get("theme") != "light"
    return redirect_back(url_for("home"))
