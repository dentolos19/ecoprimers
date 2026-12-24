"""Events: the list, one event, and signing up for it."""

from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload

from lib import accounts, clock, weather
from lib.accounts import require_login
from lib.database import add_once, commit, contains, sql
from lib.forms import parse_date, text_field
from lib.models import Event, EventAttendee
from main import app


def today() -> str:
    """Returns the date in Singapore, where the events are."""
    return clock.today().isoformat()


def upcoming_events(limit: int) -> list[Event]:
    return (
        sql.session.query(Event)
        .options(joinedload(Event.attendees))
        .filter(Event.date >= today())
        .order_by(Event.date, Event.title)
        .limit(limit)
        .all()
    )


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
