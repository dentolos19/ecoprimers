"""The Flask app and what it needs before a request. Importing it registers every route."""

import os

from flask import Flask

from lib import database, env, files, format, google, http, pages, storage

app = Flask(
    __name__, static_folder=None, template_folder=str(files.root() / "templates")
)


def prepare(environ) -> None:
    """Sets up what depends on the Worker's bindings, which only arrive with a request."""
    # Mirror string bindings into os.environ before any handler reads them.
    env.sync(environ.get("workers.env"))
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    google.init(app)


handle_request = app.wsgi_app


def wsgi_app(environ, start_response):
    prepare(environ)
    return handle_request(environ, start_response)


app.wsgi_app = wsgi_app

http.init(app)
format.init(app)
pages.init(app)
storage.init(app)
database.init(app)

# Each module registers its routes on `app`, so they are imported after it exists.
from routes import (  # noqa: F401
    admin,
    admin_api,
    auth,
    chat,
    chat_api,
    community,
    engagement,
    events,
    home,
    messaging,
    messaging_api,
    profile,
)
