import os
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy.orm import joinedload

from lib import accounts, news, weather
from lib.database import add_once, commit, contains, sql
from lib.models import Event, EventAttendee, Task
from main import app
from utils import parse_date, redirect_back, require_login, text_field


def today() -> str:
    """Returns the date in UTC, which is never ahead of the date in Singapore, where the events are."""
    return datetime.now(UTC).date().isoformat()


@app.context_processor
def init():
    user = accounts.current_user()
    return {
        "len": len,
        "enumerate": enumerate,
        "static": lambda path: (
            "/" + path.lstrip("/")
            if path.lstrip("/") == "icon.png"
            else "/static/" + path.lstrip("/")
        ),
        "turnstile_site_key": os.environ.get("TURNSTILE_SITE_KEY", ""),
        "password_rule": accounts.PASSWORD_RULE,
        "current_date": today(),
        "is_logged_in": user is not None,
        "is_admin_user": accounts.is_admin(),
        "user_id": user.id if user else None,
        "user_name": user.name if user else "",
        "user_points": user.points if user else 0,
        # `None` until the user picks one, which leaves the choice to their system.
        "dark_mode": session.get("dark_mode"),
    }


@app.route("/functions/darkmode", methods=["POST"])
def toggle_dark_mode():
    session["dark_mode"] = request.form.get("theme") != "light"
    return redirect_back(url_for("home"))


def upcoming_events(limit: int) -> list[Event]:
    return (
        sql.session.query(Event)
        .options(joinedload(Event.attendees))
        .filter(Event.date >= today())
        .order_by(Event.date, Event.title)
        .limit(limit)
        .all()
    )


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


@app.route("/events")
@require_login
def events():
    from_date = parse_date(request.args.get("fromDate"))
    to_date = parse_date(request.args.get("toDate"))
    location = request.args.get("location")
    search_query = request.args.get("search", "").strip()

    query = sql.session.query(Event).options(joinedload(Event.attendees))

    if from_date:
        query = query.filter(Event.date >= from_date.isoformat())
    if to_date:
        query = query.filter(Event.date <= to_date.isoformat())
    if location:
        query = query.filter(Event.location == location)

    if search_query:
        query = query.filter(
            contains(Event.title, search_query)
            | contains(Event.description, search_query)
        )

    locations = (
        sql.session.query(Event.location).distinct().order_by(Event.location).all()
    )
    found = query.order_by(Event.date, Event.title).all()

    return render_template(
        "events.html",
        upcoming=[event for event in found if event.date >= today()],
        past=[event for event in reversed(found) if event.date < today()],
        filtered=bool(from_date or to_date or location or search_query),
        locations=[location for (location,) in locations],
        user_id=accounts.require_user().id,
    )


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


def find_event(event_id: str | None) -> Event:
    event = sql.session.get(Event, event_id) if event_id else None
    if event is None:
        abort(404, "This event does not exist or was removed.")
    return event


def find_attendance(event_id: str) -> EventAttendee | None:
    user = accounts.current_user()
    if user is None:
        return None
    return (
        sql.session.query(EventAttendee)
        .filter_by(event_id=event_id, user_id=user.id)
        .first()
    )


def has_ended(event: Event) -> bool:
    return event.date < today()


@app.route("/event/details")
def event_info():
    event = find_event(request.args.get("id"))
    return render_template(
        "event-details.html",
        event=event,
        attending=find_attendance(event.id) is not None,
        ended=has_ended(event),
        weather=None if has_ended(event) else weather.current(event.location),
    )


@app.route("/event/signup", methods=["GET", "POST"])
@require_login
def event_signup():
    event = find_event(request.args.get("id"))
    event_id = event.id
    user = accounts.require_user()

    if find_attendance(event_id):
        flash("You are already signed up for this event.", "info")
        return redirect(url_for("event_info", id=event_id))

    if has_ended(event):
        flash("This event has ended, so it no longer takes sign-ups.", "info")
        return redirect(url_for("event_info", id=event_id))

    if request.method == "POST":
        add_once(sql.session, EventAttendee, event_id=event_id, user_id=user.id)
        if commit("event_signup_failed", event_id=event_id):
            flash("You are signed up. See you there!", "success")
        else:
            flash("We could not sign you up. Please try again.", "danger")
        return redirect(url_for("event_info", id=event_id))

    return render_template("event-signup.html", event=event, user=user)


@app.route("/event/withdraw", methods=["POST"])
@require_login
def event_withdraw():
    event_id = find_event(text_field("event_id", 100)).id

    attendee = find_attendance(event_id)
    if not attendee:
        flash("You are not signed up for this event.", "info")
        return redirect(url_for("event_info", id=event_id))

    sql.session.delete(attendee)
    if commit("event_withdrawal_failed", event_id=event_id):
        flash("You withdrew from the event.", "success")
    else:
        flash("We could not withdraw you. Please try again.", "danger")

    return redirect(url_for("event_info", id=event_id))


from routing.admin import *
from routing.admin_api import *
from routing.auth import *
from routing.chat import *
from routing.chat_api import *
from routing.community import *
from routing.engagement import *
from routing.engagement import next_reward, tasks_rewarded_today
from routing.messaging import *
from routing.messaging_api import *
from routing.profile import *
