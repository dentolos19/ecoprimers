"""Request-scoped SQLAlchemy sessions on D1 in the Worker and on SQLite elsewhere."""

from typing import Any

from flask import Flask, g, request
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.dialects import registry
from sqlalchemy.orm import Session

registry.register("sqlite.d1", "lib.d1", "D1Dialect")

GUARD = "SELECT json(CASE WHEN {condition} THEN '1' ELSE 'guard failed' END)"


class Database:
    @property
    def engine(self) -> Engine:
        if "db_engine" not in g:
            from lib import d1

            binding = request.environ["workers.env"].DATABASE
            g.db_engine = create_engine(
                "sqlite+d1://", creator=lambda: d1.connect(binding)
            )
        return g.db_engine

    @property
    def session(self) -> Session:
        if "db_session" not in g:
            g.db_session = Session(self.engine)
        return g.db_session


sql = Database()


def sqlite_engine(url: str = "sqlite://") -> Engine:
    """Creates a SQLite engine that enforces foreign keys, as D1 does."""
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

    return engine


def guard(session: Session, condition: str, **parameters: Any) -> None:
    """Fails the commit unless `condition` holds when the session's writes are applied.

    On D1 the check runs first in the commit's batch, so it sees the same rows as the writes after it. On SQLite it
    runs at once, inside the open transaction.
    """
    session.execute(
        text(GUARD.format(condition=condition)),
        parameters,
        execution_options={"batch": True},
    )


def init(app: Flask) -> None:
    @app.teardown_appcontext
    def close_database(error):
        session = g.pop("db_session", None)
        if session is not None:
            session.close()
        engine = g.pop("db_engine", None)
        if engine is not None:
            engine.dispose()
