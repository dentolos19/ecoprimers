from flask import render_template

from lib.accounts import require_login
from main import app


@app.route("/chat")
@require_login
def chat():
    return render_template("chat.html")
