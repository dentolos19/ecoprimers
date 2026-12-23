import io
from collections import defaultdict
from datetime import UTC, datetime

import requests
from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy import and_, exists, select

from lib import accounts, ai, env, limits, storage
from lib.database import commit, guard, sql
from lib.enums import TransactionType
from lib.log import log_error
from lib.models import Product, Task, TaskStatus, Transaction, User
from lib.prompts import load
from main import app
from utils import require_login

# Cloudflare's documented always-pass Turnstile secret, which every stage except production uses.
test_secret_key = "1x0000000000000000000000000000000AA"
ALREADY_REWARDED = "You already earned points for this task today. Come back tomorrow."


def rewarded_today(user_id: str, task_id: str):
    """Matches the row that says a user earned this task's points since midnight UTC."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return and_(
        TaskStatus.user_id == user_id,
        TaskStatus.task_id == task_id,
        TaskStatus.completed,
        TaskStatus.updated_at >= midnight,
    )


def reward_task(user: User, task: Task) -> bool:
    """Gives a user a task's points, at most once a day."""
    user_id, task_id = user.id, task.id
    status = (
        sql.session.query(TaskStatus)
        .filter_by(user_id=user_id, task_id=task_id)
        .first()
    )
    # Two verifications can finish together, so the commit checks the day's limit again.
    guard(sql.session, ~exists().where(rewarded_today(user_id, task_id)))
    if status is None:
        status = TaskStatus(user_id=user_id, task_id=task_id, attempts=0)
        sql.session.add(status)
    status.completed = True
    status.attempts += 1
    # Increments in SQL, so a concurrent change to the balance is kept.
    user.points = User.points + task.points
    sql.session.add(
        Transaction(
            user_id=user_id,
            type=TransactionType.EARNED,
            amount=task.points,
            description=f"Points rewarded for verifying task: {task.name}.",
        )
    )
    return commit("task_reward_failed", user_id=user_id, task_id=task_id)


@app.route("/engagement/tasks")
@require_login
def tasks():
    return render_template(
        "tasks.html",
        user=accounts.require_user(),
        tasks=sql.session.query(Task).order_by(Task.name).all(),
    )


@app.route("/engagement/tasks/<id>", methods=["GET", "POST"])
@require_login
def tasks_verify(id):
    task = sql.session.get(Task, id)
    if task is None:
        abort(404, "This task does not exist or was removed.")
    user = accounts.require_user()

    if request.method == "GET":
        return render_template("tasks-verify.html", task=task)

    file = request.files.get("image")
    if not file:
        flash("Choose an image first.", "danger")
        return redirect(request.path)
    try:
        image, content_type = storage.read_image(file)
    except storage.InvalidImage:
        flash(storage.INVALID_IMAGE, "danger")
        return redirect(request.path)

    if sql.session.query(TaskStatus.id).filter(rewarded_today(user.id, id)).first():
        flash(ALREADY_REWARDED, "info")
        return redirect(url_for("tasks"))
    if not limits.check_ai(user.id):
        flash("Too many attempts. Wait a minute and try again.", "danger")
        return redirect(request.path)

    try:
        result = ai.analyze_image(
            load("verify").format(criteria=task.criteria), image, content_type
        )
    except ai.AIUnavailable:
        flash("We could not check your image. Please try again.", "danger")
        return redirect(request.path)

    # Only a JSON `true` earns points; a string such as "false" is also truthy.
    accepted = result.get("answer") is True
    if accepted and not reward_task(user, task):
        flash("We could not add your points. Please try again.", "danger")
        return redirect(request.path)

    reasoning = result.get("reasoning")
    return render_template(
        "tasks-verify-status.html",
        task=task,
        accepted=accepted,
        reasoning=reasoning if isinstance(reasoning, str) else "",
    )


@app.route("/engagement/rewards")
@require_login
def rewards():
    return render_template(
        "rewards.html",
        user=accounts.require_user(),
        products=sql.session.query(Product).order_by(Product.points).all(),
    )


@app.route("/engagement/points")
@require_login
def points():
    # An unfinished page that nothing linked to; rewards show the same balance.
    return redirect(url_for("rewards"))


@app.route("/engagement/redeem/<product_id>", methods=["POST"])
@require_login
def redeem_reward(product_id):
    user_id = accounts.require_user().id
    turnstile_response = request.form.get("cf-turnstile-response")
    if not turnstile_response:
        flash("Complete the security check before redeeming a reward.", "danger")
        return redirect(url_for("rewards"))

    hostname = request.host.split(":", 1)[0]
    data = {
        "secret": env.get("TURNSTILE_SECRET_KEY"),
        "response": turnstile_response,
    }

    remoteip = request.headers.get("CF-Connecting-IP")
    if remoteip:
        data["remoteip"] = remoteip

    try:
        response = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data=data,
            timeout=10,
        )
        result = response.json()
    except (requests.RequestException, ValueError) as error:
        log_error("turnstile_unavailable", error)
        flash("The security check is unavailable. Please try again.", "danger")
        return redirect(url_for("rewards"))

    # Cloudflare's always-pass test secret answers with `example.com` and no action, so stages that use it skip
    # those two checks.
    testing = data["secret"] == test_secret_key
    if (
        not response.ok
        or not result.get("success")
        or (not testing and result.get("action") != "redeem-reward")
        or (not testing and (not hostname or result.get("hostname") != hostname))
    ):
        flash("The security check failed. Please try again.", "danger")
        return redirect(url_for("rewards"))

    user = accounts.require_user()
    product = sql.session.get(Product, product_id)

    if product is None:
        flash("This reward does not exist or was removed.", "danger")
    elif product.stock <= 0:
        flash("This reward is out of stock.", "danger")
    elif product.points < 0:
        flash("This reward is not available.", "danger")
    elif user.points < product.points:
        flash("You do not have enough points for this reward.", "danger")
    else:
        name, price = product.name, product.points
        # D1 has no row locks, so the commit first checks that the stock, price, and balance still allow the
        # redemption, and applies nothing otherwise.
        guard(
            sql.session,
            and_(
                select(Product.stock).where(Product.id == product_id).scalar_subquery()
                > 0,
                select(Product.points).where(Product.id == product_id).scalar_subquery()
                == price,
                select(User.points).where(User.id == user_id).scalar_subquery()
                >= price,
            ),
        )
        product.stock = Product.stock - 1
        user.points = User.points - price
        sql.session.add(
            Transaction(
                user_id=user_id,
                type=TransactionType.REDEMPTION,
                amount=price,
                description=f"Points deducted by redeeming reward {name}.",
            )
        )
        if commit("redemption_failed", user_id=user_id, product_id=product_id):
            flash(f"You redeemed {name}.", "success")
        else:
            flash("We could not redeem this reward. Please try again.", "danger")

    return redirect(url_for("rewards"))


@app.route("/engagement/transactions")
@require_login
def transactions():
    user_id = accounts.require_user().id
    user_transactions = (
        sql.session.query(Transaction)
        .filter_by(user_id=user_id)
        .order_by(Transaction.created_at.desc())
        .all()
    )

    return render_template("transactions.html", transactions=user_transactions)


@app.route("/transactions/export")
@require_login
def export_transactions():
    import xlsxwriter

    user_id = accounts.require_user().id
    user_transactions = (
        sql.session.query(Transaction)
        .filter_by(user_id=user_id)
        .order_by(Transaction.created_at.desc())
        .all()
    )

    if not user_transactions:
        flash("You have no transactions to download yet.", "info")
        return redirect(url_for("transactions"))

    # Convert transactions to a list of dictionaries
    transactions_data = [
        {
            "Date": transaction.created_at.strftime("%d/%m/%Y"),
            "Description": transaction.description,
            "Points": transaction.amount,
            "Type": transaction.type.value,
        }
        for transaction in user_transactions
    ]

    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(
        output,
        {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False},
    )
    worksheet = workbook.add_worksheet("Transactions")
    header = workbook.add_format({"bold": True})

    columns = list(transactions_data[0])
    for column, name in enumerate(columns):
        worksheet.write(0, column, name, header)
    for row, transaction in enumerate(transactions_data, start=1):
        for column, name in enumerate(columns):
            worksheet.write(row, column, transaction[name])

    workbook.close()

    output.seek(0)

    # Send file as downloadable attachment
    return send_file(
        output,
        as_attachment=True,
        download_name="transactions.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/transactions/dashboard")
@require_login
def dashboard():
    user_id = accounts.require_user().id
    transactions = (
        sql.session.query(Transaction)
        .filter_by(user_id=user_id)
        .order_by(Transaction.created_at.asc())
        .all()
    )

    if not transactions:
        flash("You have no transactions to chart yet.", "info")
        return redirect(url_for("transactions"))

    amounts = [transaction.amount for transaction in transactions]
    dates = [
        transaction.created_at.strftime("%Y-%m-%d") for transaction in transactions
    ]
    types = [transaction.type.value for transaction in transactions]
    total_earned = sum(
        amount
        for amount, transaction_type in zip(amounts, types)
        if transaction_type == "earned"
    )
    total_redeemed = abs(
        sum(
            amount
            for amount, transaction_type in zip(amounts, types)
            if transaction_type == "redemption"
        )
    )
    net_transactions = total_earned - total_redeemed

    daily_amounts = defaultdict(int)
    for date, amount in zip(dates, amounts):
        daily_amounts[date] += amount

    type_amounts = defaultdict(int)
    for transaction_type, amount in zip(types, amounts):
        type_amounts[transaction_type] += abs(amount)

    daily_totals = list(daily_amounts.values())
    stats = {
        "avg_transaction": sum(amounts) / len(amounts),
        "daily_average": sum(daily_totals) / len(daily_totals),
        "max_transaction": max(amounts),
        "total_transactions": len(transactions),
    }

    return render_template(
        "dashboard.html",
        chart_data={
            "amounts": amounts,
            "dates": list(daily_amounts),
            "daily_amounts": list(daily_amounts.values()),
            "transaction_types": types,
            "type_amounts": dict(type_amounts),
        },
        total_earned=total_earned,
        total_redeemed=total_redeemed,
        net_transactions=net_transactions,
        stats=stats,
    )
