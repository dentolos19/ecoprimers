import requests
from flask import flash, redirect, render_template, request, session, url_for

from lib import accounts, email, google, limits
from lib.accounts import after_sign_in
from lib.database import commit, sql
from lib.forms import birthday_field, text_field
from lib.log import log_error
from lib.models import User, UserRole, now
from main import app

TOO_MANY_ATTEMPTS = "Too many attempts. Please wait a minute and try again."
EMAIL_TAKEN = "An account with this email already exists."


@app.route("/login", methods=["GET", "POST"])
def login():
    if accounts.current_user():
        return redirect(url_for("home"))

    # Posts are public, so signing in to like one starts from a link instead of a page that asks for it.
    if post_id := request.args.get("post"):
        session["next"] = url_for("community_posted", post_id=post_id[:100])

    address = text_field("email", 254)
    if request.method == "POST":
        if not limits.check("login", address):
            flash(TOO_MANY_ATTEMPTS, "danger")
            return render_template("login.html", email=address), 429

        user = accounts.find_user(address)
        # Runs for unknown addresses too, so the time taken does not reveal who has an account.
        matches = accounts.verify_password(user, request.form.get("password", ""))
        if user and matches:
            response = after_sign_in(
                user, url_for("admin" if user.role == UserRole.ADMIN else "home")
            )
            flash("You are signed in.", "success")
            return response

        flash("Invalid email or password. Please try again.", "danger")
        return render_template("login.html", email=address), 401

    return render_template("login.html", email=address)


@app.route("/login/google")
def login_google():
    if not google.is_enabled():
        return redirect(url_for("login"))

    # Google needs an absolute callback URL.
    callback = url_for(  # nosemgrep: python.flask.security.audit.flask-url-for-external-true.flask-url-for-external-true
        "login_authorize", _external=True
    )
    try:
        return google.auth.authorize_redirect(callback)
    except requests.RequestException as error:
        log_error("google_unavailable", error)
        flash("Google sign-in is unavailable. Please try again.", "danger")
        return redirect(url_for("login"))


def google_profile() -> dict | None:
    """Exchanges Google's answer for a profile, or returns `None` when it cannot be trusted."""
    from authlib.common.errors import AuthlibBaseError
    from joserfc.errors import JoseError

    try:
        # Checks the state, the nonce, and the ID token's signature, issuer, audience, and expiry.
        profile = google.auth.authorize_access_token().get("userinfo")
    except (
        AuthlibBaseError,
        JoseError,
        requests.RequestException,
        ValueError,
    ) as error:
        log_error("google_sign_in_failed", error)
        return None
    # An unverified address could belong to someone else's account here.
    if (
        not profile
        or profile.get("email_verified") is not True
        or not profile.get("email")
    ):
        return None
    return profile


@app.route("/login/authorize")
def login_authorize():
    profile = google_profile()
    if profile is None:
        flash("Google sign-in did not finish. Please try again.", "danger")
        return redirect(url_for("login"))

    address = profile["email"]
    user = accounts.find_user(address)
    created = user is None

    if user is None:
        user = User(
            email=address,
            name=profile.get("name") or address.split("@")[0],
            password=accounts.unusable_password(),
        )
        sql.session.add(user)
        message = "Your account was created with Google."
    elif user.email_verified_at is None and accounts.has_password(user):
        # Someone else may have signed up with this address, so their password must not keep working.
        user.password = accounts.unusable_password()
        message = "You are signed in. We removed this account's password because its email was never confirmed. Use Forgot Password to set a new one."
    else:
        message = "You are signed in."
        if not user.password:
            user.password = accounts.unusable_password()

    if user.email_verified_at is None:
        user.email_verified_at = now()

    if not commit("google_account_failed"):
        flash("We could not sign you in. Please try again.", "danger")
        return redirect(url_for("login"))

    response = after_sign_in(user, url_for("home"))
    flash(message, "success")
    if created and limits.check_email(address):
        email.send_welcome(address)

    return response


def signup_problem(name: str, address: str, password: str) -> str | None:
    if not name:
        return "Enter your name."
    if not accounts.is_email(address):
        return "Enter a valid email address."
    if not accounts.is_strong_password(password):
        return accounts.PASSWORD_RULE
    if accounts.find_user(address):
        return EMAIL_TAKEN
    return None


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if accounts.current_user():
        return redirect(url_for("home"))
    if request.method == "GET":
        return render_template("signup.html", form={})

    address = text_field("email", 254)
    name = text_field("name", 100)
    password = request.form.get("password", "")

    if not limits.check("signup", address):
        flash(TOO_MANY_ATTEMPTS, "danger")
        return render_template("signup.html", form=request.form), 429

    problem = signup_problem(name, address, password)
    if problem is None:
        sql.session.add(
            User(
                email=address,
                name=name,
                password=accounts.hash_password(password),
                bio=text_field("bio", 1000),
                birthday=birthday_field(),
            )
        )
        if commit("sign_up_failed"):
            flash("Your account was created. You can now sign in.", "success")
            if limits.check_email(address):
                email.send_welcome(address)
            return redirect(url_for("login"))
        problem = "We could not create your account. Please try again."

    flash(problem, "danger")
    return render_template("signup.html", form=request.form), 400


@app.route("/logout", methods=["POST"])
def logout():
    accounts.sign_out()
    flash("You are signed out.", "success")
    return redirect(url_for("home"))


@app.route("/reset_password", methods=["GET", "POST"])
def reset_password():
    if request.method == "POST":
        address = text_field("email", 254)

        if not limits.check("reset", address):
            flash(TOO_MANY_ATTEMPTS, "danger")
            return render_template("reset-password.html"), 429

        user = accounts.find_user(address)
        if user and limits.check_email(user.email):
            link = url_for(  # nosemgrep: python.flask.security.audit.flask-url-for-external-true.flask-url-for-external-true
                "choose_password",
                token=accounts.create_reset_token(user),
                _external=True,
            )
            email.send_password_reset(user.email, link)

        # The same answer for every address, so this page does not reveal who has an account.
        flash(
            "If that address has an account, a reset link is on its way. It expires in an hour.",
            "success",
        )
        return redirect(url_for("login"))

    return render_template("reset-password.html")


@app.route("/reset_password/<token>", methods=["GET", "POST"])
def choose_password(token):
    user = accounts.read_reset_token(token)
    if user is None:
        flash(
            "This reset link expired or was already used. Request a new one.", "danger"
        )
        return redirect(url_for("reset_password"))

    if request.method == "POST":
        password = request.form.get("new_password", "")
        if not accounts.is_strong_password(password):
            flash(accounts.PASSWORD_RULE, "danger")
            return render_template("choose-password.html"), 400

        user.password = accounts.hash_password(password)
        # Opening the link proves that the address is theirs.
        user.email_verified_at = now()
        if commit("password_reset_failed"):
            flash("Your password was changed. You can now sign in.", "success")
            return redirect(url_for("login"))
        flash("We could not change your password. Please try again.", "danger")

    return render_template("choose-password.html")
