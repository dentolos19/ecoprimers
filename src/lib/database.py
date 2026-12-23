"""Request-scoped SQLAlchemy sessions on D1 in the Worker and on SQLite elsewhere."""

import uuid
from typing import Any

from flask import Flask, g, request
from sqlalchemy import (
    ColumnElement,
    Engine,
    case,
    create_engine,
    event,
    exists,
    func,
    insert,
    literal,
    select,
)
from sqlalchemy.dialects import registry
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from lib.log import log_error
from lib.models import Base, now

registry.register("sqlite.d1", "lib.d1", "D1Dialect")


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


def commit(event: str, **ids: object) -> bool:
    """Commits the request's writes. On failure, logs `event`, discards the writes, and returns `False`."""
    try:
        sql.session.commit()
    except SQLAlchemyError as error:
        sql.session.rollback()
        log_error(event, error, **ids)
        return False
    return True


def guard(session: Session, condition: ColumnElement[bool]) -> None:
    """Fails the commit unless `condition` holds when the session's writes are applied.

    The statement selects `json('guard failed')` when the condition is false, which SQLite rejects as malformed JSON.
    On D1 the check runs first in the commit's batch, so it sees the same rows as the writes after it. On SQLite it
    runs at once, inside the open transaction.
    """
    # Core execution, unlike `Session.execute`, neither autoflushes nor expects the rows a deferred statement lacks.
    if session.autoflush:
        session.flush()
    session.connection().execute(
        select(func.json(case((condition, "1"), else_="guard failed"))),
        execution_options={"batch": True},
    )


def add_once(session: Session, model: type[Base], **values: str) -> None:
    """Adds a row unless one with the same values exists when the session's writes are applied.

    Two requests can both find nothing before either writes, such as a double click, so the insert checks again.
    """
    moment = now()
    row = {"id": str(uuid.uuid4()), "created_at": moment, "updated_at": moment} | values
    columns = model.__table__.columns
    missing = ~exists().where(
        *(getattr(model, name) == value for name, value in values.items())
    )
    source = select(
        *(literal(value, columns[name].type) for name, value in row.items())
    ).where(missing)
    session.connection().execute(
        insert(model).from_select(list(row), source, include_defaults=False)
    )


def contains(column: Any, text: str) -> ColumnElement[bool]:
    """Matches a column that contains `text` in any letter case, with every character taken literally.

    It does not use `LIKE`, because D1 fails on patterns over 50 bytes.
    """
    return func.instr(func.lower(column), func.lower(text)) > 0


def init(app: Flask) -> None:
    @app.teardown_appcontext
    def close_database(error):
        session = g.pop("db_session", None)
        if session is not None:
            session.close()
        engine = g.pop("db_engine", None)
        if engine is not None:
            engine.dispose()
