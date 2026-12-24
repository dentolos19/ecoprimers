from typing import Any

from flask import flash, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload

from lib import accounts, storage
from lib.accounts import require_admin
from lib.database import commit, contains, sql
from lib.forms import birthday_field, parse_date, text_field
from lib.models import (
    Base,
    Event,
    EventAttendee,
    Product,
    Task,
    Transaction,
    User,
    UserRole,
)
from main import app
from routes.auth import EMAIL_TAKEN

NAME_LIMIT = 200
TEXT_LIMIT = 5000
RETRY = "Please try again."
OWN_ROLE = "You cannot remove your own administrator role. Ask another administrator."


class InvalidForm(ValueError):
    """A form problem, with a message for the administrator."""


def required(name: str, label: str, limit: int = NAME_LIMIT) -> str:
    value = text_field(name, limit)
    if not value:
        raise InvalidForm(f"Enter the {label}.")
    return value


def whole_number(name: str, label: str) -> int:
    try:
        value = int(request.form.get(name, ""))
    except ValueError:
        value = -1
    if not 0 <= value <= 1_000_000_000:
        raise InvalidForm(f"Enter the {label} as a whole number of 0 or more.")
    return value


def uploaded_image(current: str | None = None) -> str | None:
    """Stores the form's image, or keeps the current one when none was chosen."""
    image = request.files.get("image")
    if not image:
        return current
    try:
        return storage.upload_image(image)
    except storage.InvalidImage as error:
        raise InvalidForm(storage.INVALID_IMAGE) from error


def save(noun: str, changed: str) -> bool:
    if commit(f"{noun}_save_failed"):
        flash(f"The {noun} was {changed}.", "success")
        return True
    flash(f"We could not save the {noun}. {RETRY}", "danger")
    return False


def remove(row: Base, noun: str) -> None:
    sql.session.delete(row)
    if commit(f"{noun}_deletion_failed"):
        flash(f"The {noun} was deleted.", "success")
    elif noun == "user":
        flash(
            "This user could not be deleted. Accounts with posts, messages, transactions, or other activity must be kept.",
            "danger",
        )
    else:
        flash(f"We could not delete the {noun}. {RETRY}", "danger")


def confirm_deletion(
    noun: str, field: str, label: str, value: str, effect: str = ""
) -> str:
    return render_template(
        "admin/delete.html",
        effect=effect,
        noun=noun,
        field=field,
        label=label,
        value=value,
        cancel=url_for(f"admin_{noun}s"),
    )


def missing(noun: str, route: str):
    flash(f"The {noun} does not exist or was removed.", "danger")
    return redirect(url_for(route))


@app.route("/admin")
@app.route("/admin/dashboard")
@require_admin
def admin():
    return render_template("admin/dashboard.html")


def read_event(event: Event) -> None:
    event.title = required("title", "title")
    event.description = required("description", "description", TEXT_LIMIT)
    event.location = required("location", "location")
    day = parse_date(text_field("date", 10))
    if day is None:
        raise InvalidForm("Enter the date.")
    event.date = day.isoformat()
    event.image_url = uploaded_image(event.image_url)


@app.route("/admin/events")
@require_admin
def admin_events():
    search = request.args.get("search", "").strip()
    query = sql.session.query(Event).order_by(Event.date.desc())
    if search:
        query = query.filter(contains(Event.title, search))
    return render_template("admin/events.html", events=query.all(), search=search)


@app.route("/admin/events/new", methods=["GET", "POST"])
@require_admin
def admin_events_new():
    if request.method == "POST":
        event = Event()
        try:
            read_event(event)
        except InvalidForm as error:
            flash(str(error), "danger")
            return render_template("admin/event.html", form=request.form), 400
        sql.session.add(event)
        if save("event", "created"):
            return redirect(url_for("admin_events"))

    return render_template("admin/event.html", form=request.form)


@app.route("/admin/events/<id>", methods=["GET", "POST"])
@require_admin
def admin_events_manage(id):
    event = (
        sql.session.query(Event)
        .options(joinedload(Event.attendees).joinedload(EventAttendee.user))
        .filter_by(id=id)
        .first()
    )
    if event is None:
        return missing("event", "admin_events")

    if request.method == "POST":
        try:
            read_event(event)
        except InvalidForm as error:
            sql.session.rollback()
            flash(str(error), "danger")
            page = render_template("admin/event.html", event=event, form=request.form)
            return page, 400
        save("event", "updated")
        return redirect(url_for("admin_events"))

    return render_template("admin/event.html", event=event, form=event)


@app.route("/admin/events/<id>/delete", methods=["GET", "POST"])
@require_admin
def admin_events_delete(id):
    event = sql.session.get(Event, id)
    if event is None:
        return missing("event", "admin_events")

    if request.method == "POST":
        if event.title.strip() != text_field("title", NAME_LIMIT):
            flash("The title does not match. Please try again.", "danger")
            return redirect(request.path)
        remove(event, "event")
        return redirect(url_for("admin_events"))

    return confirm_deletion(
        "event", "title", "Title", event.title, "Everyone's sign-ups go with it."
    )


def read_user(user: User) -> None:
    name = required("name", "name")
    address = text_field("email", 254)
    if not accounts.is_email(address):
        raise InvalidForm("Enter a valid email address.")
    owner = accounts.find_user(address)
    if owner is not None and owner.id != user.id:
        raise InvalidForm(EMAIL_TAKEN)
    if address != user.email:
        user.email = address
        user.email_verified_at = None
    user.name = name
    user.bio = text_field("bio", 1000)
    user.birthday = birthday_field()
    role = UserRole.ADMIN if request.form.get("role") == "admin" else UserRole.USER
    if role != user.role and user.id == accounts.require_user().id:
        # Someone else has to do it, so the platform always keeps an administrator.
        raise InvalidForm(OWN_ROLE)
    user.role = role


@app.route("/admin/users")
@require_admin
def admin_users():
    search = request.args.get("search", "").strip()
    query = sql.session.query(User).order_by(User.name)
    if search:
        query = query.filter(contains(User.name, search) | contains(User.email, search))
    return render_template("admin/users.html", users=query.all(), search=search)


@app.route("/admin/users/new", methods=["GET", "POST"])
@require_admin
def admin_users_new():
    if request.method == "POST":
        user = User()
        password = request.form.get("password", "")
        try:
            read_user(user)
            if not accounts.is_strong_password(password):
                raise InvalidForm(accounts.PASSWORD_RULE)
        except InvalidForm as error:
            flash(str(error), "danger")
            return render_template("admin/user.html", form=request.form), 400
        user.password = accounts.hash_password(password)
        sql.session.add(user)
        if save("user", "created"):
            return redirect(url_for("admin_users"))

    return render_template("admin/user.html", form=request.form)


def render_user(user: User, form: Any) -> str:
    return render_template(
        "admin/user.html",
        user=user,
        form=form,
        attendings=sql.session.query(EventAttendee)
        .options(joinedload(EventAttendee.event))
        .filter_by(user_id=user.id)
        .all(),
        transactions=sql.session.query(Transaction)
        .filter_by(user_id=user.id)
        .order_by(Transaction.created_at.desc())
        .all(),
    )


@app.route("/admin/users/<id>", methods=["GET", "POST"])
@require_admin
def admin_users_manage(id):
    user = sql.session.get(User, id)
    if user is None:
        return missing("user", "admin_users")

    if request.method == "POST":
        own = user.id == accounts.require_user().id
        try:
            read_user(user)
        except InvalidForm as error:
            sql.session.rollback()
            flash(str(error), "danger")
            return render_user(user, request.form), 400
        if save("user", "updated") and own:
            # A new address ends the account's other sessions, but not this one. The new session starts without the
            # message that `save` left in the old one.
            accounts.sign_in(user)
            flash("Your account was updated.", "success")
        return redirect(url_for("admin_users"))

    return render_user(user, user)


@app.route("/admin/users/<id>/delete", methods=["GET", "POST"])
@require_admin
def admin_users_delete(id):
    user = sql.session.get(User, id)
    if user is None:
        return missing("user", "admin_users")
    if user.id == accounts.require_user().id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("admin_users"))

    if request.method == "POST":
        if user.name.strip() != text_field("name", NAME_LIMIT):
            flash("The name does not match. Please try again.", "danger")
            return redirect(request.path)
        remove(user, "user")
        return redirect(url_for("admin_users"))

    return confirm_deletion("user", "name", "Name", user.name)


def read_task(task: Task) -> None:
    task.name = required("name", "name")
    task.description = required("description", "description", TEXT_LIMIT)
    task.criteria = required("criteria", "criteria", TEXT_LIMIT)
    task.points = whole_number("points", "points")
    task.image_url = uploaded_image(task.image_url)


@app.route("/admin/tasks")
@require_admin
def admin_tasks():
    search = request.args.get("search", "").strip()
    query = (
        sql.session.query(Task).options(joinedload(Task.players)).order_by(Task.name)
    )
    if search:
        query = query.filter(contains(Task.name, search))
    return render_template("admin/tasks.html", tasks=query.all(), search=search)


@app.route("/admin/tasks/new", methods=["GET", "POST"])
@require_admin
def admin_tasks_new():
    if request.method == "POST":
        task = Task()
        try:
            read_task(task)
        except InvalidForm as error:
            flash(str(error), "danger")
            return render_template("admin/task.html", form=request.form), 400
        sql.session.add(task)
        if save("task", "created"):
            return redirect(url_for("admin_tasks"))

    return render_template("admin/task.html", form=request.form)


@app.route("/admin/tasks/<id>", methods=["GET", "POST"])
@require_admin
def admin_tasks_manage(id):
    task = sql.session.get(Task, id)
    if task is None:
        return missing("task", "admin_tasks")

    if request.method == "POST":
        try:
            read_task(task)
        except InvalidForm as error:
            sql.session.rollback()
            flash(str(error), "danger")
            page = render_template("admin/task.html", task=task, form=request.form)
            return page, 400
        save("task", "updated")
        return redirect(url_for("admin_tasks"))

    return render_template("admin/task.html", task=task, form=task)


@app.route("/admin/tasks/<id>/delete", methods=["GET", "POST"])
@require_admin
def admin_tasks_delete(id):
    task = sql.session.get(Task, id)
    if task is None:
        return missing("task", "admin_tasks")

    if request.method == "POST":
        if task.name.strip() != text_field("name", NAME_LIMIT):
            flash("The name does not match. Please try again.", "danger")
            return redirect(request.path)
        remove(task, "task")
        return redirect(url_for("admin_tasks"))

    return confirm_deletion("task", "name", "Name", task.name)


def read_product(product: Product) -> None:
    product.name = required("name", "name")
    product.description = required("description", "description", TEXT_LIMIT)
    product.points = whole_number("points", "points")
    product.stock = whole_number("stock", "stock")
    product.image_url = uploaded_image(product.image_url)


@app.route("/admin/products")
@require_admin
def admin_products():
    search = request.args.get("search", "").strip()
    query = sql.session.query(Product).order_by(Product.name)
    if search:
        query = query.filter(contains(Product.name, search))
    return render_template("admin/products.html", products=query.all(), search=search)


@app.route("/admin/products/new", methods=["GET", "POST"])
@require_admin
def admin_products_new():
    if request.method == "POST":
        product = Product()
        try:
            read_product(product)
        except InvalidForm as error:
            flash(str(error), "danger")
            return render_template("admin/product.html", form=request.form), 400
        sql.session.add(product)
        if save("product", "created"):
            return redirect(url_for("admin_products"))

    return render_template("admin/product.html", form=request.form)


@app.route("/admin/products/<id>", methods=["GET", "POST"])
@require_admin
def admin_products_manage(id):
    product = sql.session.get(Product, id)
    if product is None:
        return missing("product", "admin_products")

    if request.method == "POST":
        try:
            read_product(product)
        except InvalidForm as error:
            sql.session.rollback()
            flash(str(error), "danger")
            page = render_template(
                "admin/product.html", product=product, form=request.form
            )
            return page, 400
        save("product", "updated")
        return redirect(url_for("admin_products"))

    return render_template("admin/product.html", product=product, form=product)


@app.route("/admin/products/<id>/delete", methods=["GET", "POST"])
@require_admin
def admin_products_delete(id):
    product = sql.session.get(Product, id)
    if product is None:
        return missing("product", "admin_products")

    if request.method == "POST":
        if product.name.strip() != text_field("name", NAME_LIMIT):
            flash("The name does not match. Please try again.", "danger")
            return redirect(request.path)
        remove(product, "product")
        return redirect(url_for("admin_products"))

    return confirm_deletion("product", "name", "Name", product.name)


@app.route("/admin/transactions")
@require_admin
def admin_transactions():
    transactions = (
        sql.session.query(Transaction)
        .options(joinedload(Transaction.user))
        .order_by(Transaction.created_at.desc())
        .all()
    )
    return render_template("admin/transactions.html", transactions=transactions)


@app.route("/admin/transactions/<id>")
@require_admin
def admin_transactions_view(id):
    transaction = sql.session.get(Transaction, id)
    if transaction is None:
        return missing("transaction", "admin_transactions")
    return render_template("admin/transaction.html", transaction=transaction)


@app.route("/admin/transactions/<id>/delete", methods=["GET", "POST"])
@require_admin
def admin_transactions_delete(id):
    transaction = sql.session.get(Transaction, id)
    if transaction is None:
        return missing("transaction", "admin_transactions")

    if request.method == "POST":
        if transaction.id != text_field("id", 100):
            flash("The ID does not match. Please try again.", "danger")
            return redirect(request.path)
        remove(transaction, "transaction")
        return redirect(url_for("admin_transactions"))

    return confirm_deletion(
        "transaction",
        "id",
        "ID",
        transaction.id,
        "The member's points stay as they are.",
    )
