import os

from flask import Flask

from lib import database, files, format, google, http, storage

# Load environment variables outside the Workers runtime
from utils import load_environment

load_environment()

# Initialize Flask app
app = Flask(
    __name__, static_folder=None, template_folder=str(files.root() / "templates")
)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")


original_wsgi_app = app.wsgi_app


def prepare(environ) -> None:
    """Initialize Worker bindings and services before a request."""
    from lib import env

    # Mirror string bindings into os.environ before any handler reads them.
    env.sync(environ.get("workers.env"))

    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")

    google.init(app)


def worker_wsgi_app(environ, start_response):
    prepare(environ)
    return original_wsgi_app(environ, start_response)


app.wsgi_app = worker_wsgi_app

# Initialize internal systems
http.init(app)
format.init(app)
storage.init(app)
database.init(app)

# Import routes into the main module
from routes import *
