import os
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy.orm import joinedload

from lib import accounts, news, weather
from lib.database import commit, sql
from lib.models import Event, EventAttendee
from main import app
from utils import redirect_back, require_login, text_field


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
        "current_date": datetime.now(UTC).date().isoformat(),
        "is_logged_in": user is not None,
        "is_admin_user": accounts.is_admin(),
        "user_id": user.id if user else None,
        # `None` until the user picks one, which leaves the choice to their system.
        "dark_mode": session.get("dark_mode"),
    }


@app.route("/functions/darkmode", methods=["POST"])
def toggle_dark_mode():
    session["dark_mode"] = request.form.get("theme") != "light"
    return redirect_back(url_for("home"))


@app.route("/")
@app.route("/home")
def home():
    return render_template("home.html", articles=news.latest()[:3])


@app.route("/news", endpoint="news")
def news_page():
    return render_template("news.html", articles=news.latest())


def iso_date(name: str) -> str | None:
    """Returns a date from the query string, ignoring anything that is not one."""
    try:
        return date.fromisoformat(request.args.get(name, "")).isoformat()
    except ValueError:
        return None


@app.route("/events")
@require_login
def events():
    from_date = iso_date("fromDate")
    to_date = iso_date("toDate")
    location = request.args.get("location")
    search_query = request.args.get("search", "").strip()

    query = sql.session.query(Event).options(joinedload(Event.attendees))

    if from_date:
        query = query.filter(Event.date >= from_date)
    if to_date:
        query = query.filter(Event.date <= to_date)
    if location:
        query = query.filter(Event.location == location)

    if search_query:
        query = query.filter(
            Event.title.ilike(f"%{search_query}%")
            | Event.description.ilike(f"%{search_query}%")
        )

    locations = (
        sql.session.query(Event.location).distinct().order_by(Event.location).all()
    )

    return render_template(
        "events.html",
        events=query.order_by(Event.date.desc()).all(),
        locations=[location for (location,) in locations],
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

        flash(f"Thank you for your S${amount:,.2f} donation!", "success")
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


@app.route("/event/details")
def event_info():
    event = find_event(request.args.get("id"))
    return render_template(
        "event-details.html",
        event=event,
        attending=find_attendance(event.id) is not None,
        weather=weather.current(event.location),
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

    if request.method == "POST":
        sql.session.add(EventAttendee(event_id=event_id, user_id=user.id))
        if commit("event_signup_failed", event_id=event_id):
            flash("You have successfully signed up for the event!", "success")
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
        flash("You have successfully withdrawn from the event.", "success")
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
from routing.messaging import *
from routing.messaging_api import *
from routing.profile import *
