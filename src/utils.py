import os
import random
import string
from datetime import date as date_type
from datetime import datetime
from functools import wraps
from urllib.parse import urlsplit, urlunsplit

import requests
from flask import flash, redirect, request, session, url_for

from lib import database
from lib.models import User, UserRole


def redirect_back(fallback: str):
    try:
        target = urlsplit(request.referrer or "")
    except ValueError:
        return redirect(fallback)
    if (
        target.scheme not in {"http", "https"}
        or target.netloc.lower() != request.host.lower()
        or target.path.startswith("//")
        or "\\" in target.path
    ):
        return redirect(fallback)
    return redirect(
        urlunsplit(("", "", target.path or "/", target.query, target.fragment))
    )


def is_web_url(url: object) -> bool:
    """Checks that a URL from outside the app is an absolute HTTP or HTTPS link, never a `javascript:` URI."""
    if not isinstance(url, str):
        return False
    try:
        target = urlsplit(url.strip())
    except ValueError:
        return False
    return target.scheme.lower() in {"http", "https"} and bool(target.netloc)


def load_environment():
    from dotenv import load_dotenv

    for file in (".env", "../.env"):
        env = os.path.join(os.getcwd(), file)
        if os.path.exists(env):
            load_dotenv(env)


def generate_random_string(length: int = 8):
    return "".join(random.choices(string.ascii_letters + string.digits, k=length))


def to_form_date(date: datetime):
    return date.strftime("%Y-%m-%d")


def from_from_date(date: str):
    return date_type.fromisoformat(date)


def get_current_user():
    if not check_logged_in():
        return None
    return database.sql.session.query(User).filter_by(id=session.get("user_id")).first()


def get_current_session():
    if not check_logged_in():
        return None
    return {
        "id": session.get("user_id"),
        "name": session.get("user_name"),
        "email": session.get("user_email"),
    }


def check_logged_in():
    return ("user_id" in session) or ("user_email" in session)


def login_user(user: User):
    session["user_id"] = user.id
    session["user_name"] = user.name
    session["user_email"] = user.email


def logout_user():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)


def check_admin_status():
    if not check_logged_in():
        return False
    user = get_current_user()
    return user is not None and user.role == UserRole.ADMIN


def require_login(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        # Check if the user is logged in
        if not check_logged_in():
            flash("You must be logged in to access this page.", "danger")
            return redirect(url_for("login"))

        return func(*args, **kwargs)

    return decorator


def require_admin(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        # Check if the user is an admin
        if not check_admin_status():
            flash("Unauthorized access! Admin only.", "danger")
            return redirect(url_for("home"))

        return func(*args, **kwargs)

    return decorator


def get_weather_data(location):
    api_key = os.environ.get("OPENWEATHER_API_KEY")
    base_url = "https://api.openweathermap.org/data/2.5/weather"

    params = {
        "q": location,
        "appid": api_key,
        "units": "metric",
    }
    response = requests.get(base_url, params=params)

    if response.status_code == 200:
        data = response.json()

        rain_chance = data.get("rain", {}).get("2h", 0)

        temperature = data["main"].get("temp", None)

        weather_description = data["weather"][0].get(
            "description", "No description available"
        )

        return {
            "rain_chance": rain_chance,
            "temperature": temperature,
            "weather_description": weather_description,
        }
    else:
        return None
