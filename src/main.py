import os

from flask import Flask

from lib import ai, database, files, google, storage

# Load environment variables outside the Workers runtime
from utils import load_environment

load_environment()

# Initialize Flask app
app = Flask(
    __name__, static_folder=None, template_folder=str(files.root() / "templates")
)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")


original_wsgi_app = app.wsgi_app


def worker_wsgi_app(environ, start_response):
    """Initialize Worker bindings and services before each WSGI request."""
    from lib import env

    workers_env = environ.get("workers.env")

    # Mirror string bindings into os.environ before any handler reads them.
    env.sync(workers_env)

    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")

    ai.init(app)
    google.init(app)

    return original_wsgi_app(environ, start_response)


app.wsgi_app = worker_wsgi_app

# Initialize internal systems
storage.init(app)
database.init(app)

# Import routes into the main module
from routes import *
