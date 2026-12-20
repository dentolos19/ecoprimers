"""A DB-API 2.0 driver over the Worker's D1 binding, so SQLAlchemy's SQLite dialect runs on D1.

D1 has no interactive transactions. Reads run at once; writes wait in the connection until `commit()` sends them
to D1 as one batch, which applies all of them or none. A statement executed with the `batch` execution option, such
as a guard from `database.guard`, waits in the same batch. See decision 0004.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite
from sqlalchemy.pool import NullPool

apilevel = "2.0"
threadsafety = 1
paramstyle = "qmark"
# D1 runs a recent SQLite; the dialect only reads this to enable features.
sqlite_version_info = (3, 45, 0)
sqlite_version = "3.45.0"

READ_PREFIXES = ("select", "with", "pragma", "values", "explain")


class Warning(Exception):
    pass


class Error(Exception):
    pass


class InterfaceError(Error):
    pass


class DatabaseError(Error):
    pass


class DataError(DatabaseError):
    pass


class OperationalError(DatabaseError):
    pass


class IntegrityError(DatabaseError):
    pass


class InternalError(DatabaseError):
    pass


class ProgrammingError(DatabaseError):
    pass


class NotSupportedError(DatabaseError):
    pass


def run(call: Callable[[], Any]) -> Any:
    """Calls the binding and waits for its promise, raising D1's errors as DB-API errors."""
    from pyodide.ffi import run_sync

    try:
        return run_sync(call())
    except Exception as error:
        message = str(error)
        kind = IntegrityError if "constraint failed" in message else OperationalError
        raise kind(message) from error


def bindable(value: Any) -> Any:
    """Binds booleans as `0` and `1`, as SQLite stores them. The Workers SDK sends `None` as `null`."""
    return int(value) if isinstance(value, bool) else value


def returns_rows(statement: str) -> bool:
    text = statement.lstrip().lower()
    return text.startswith(READ_PREFIXES) or " returning " in text


class Connection:
    """Wraps the D1 binding, which the Workers SDK wraps to convert arguments and results between Python and
    JavaScript."""

    def __init__(self, binding: Any):
        self.binding = binding
        self.pending: list[Any] = []

    def prepare(self, statement: str, parameters: Any) -> Any:
        prepared = self.binding.prepare(statement)
        values = [bindable(value) for value in parameters or ()]
        return prepared.bind(*values) if values else prepared

    def cursor(self) -> "Cursor":
        return Cursor(self)

    def commit(self) -> None:
        if not self.pending:
            return
        statements, self.pending = self.pending, []
        run(lambda: self.binding.batch(statements))

    def rollback(self) -> None:
        self.pending = []

    def close(self) -> None:
        self.pending = []


class Cursor:
    arraysize = 1

    def __init__(self, connection: Connection):
        self.connection = connection
        self.description: list[tuple] | None = None
        self.rowcount = -1
        self.lastrowid: int | None = None
        self.rows: list[tuple] = []

    def execute(self, statement: str, parameters: Any = ()) -> "Cursor":
        prepared = self.connection.prepare(statement, parameters)
        self.description, self.rows, self.rowcount = None, [], -1
        if not returns_rows(statement):
            self.connection.pending.append(prepared)
            return self
        result = run(lambda: prepared.raw({"columnNames": True}))
        names, *rows = result or [[]]
        self.description = [
            (name, None, None, None, None, None, None) for name in names
        ]
        self.rows = [tuple(row) for row in rows]
        self.rowcount = len(self.rows)
        return self

    def defer(self, statement: str, parameters: Any = ()) -> "Cursor":
        """Adds a statement to the pending batch, even one that reads, such as a guard."""
        self.connection.pending.append(self.connection.prepare(statement, parameters))
        self.description, self.rows, self.rowcount = None, [], -1
        return self

    def executemany(self, statement: str, parameters: Any) -> "Cursor":
        for values in parameters:
            self.execute(statement, values)
        return self

    def fetchone(self) -> tuple | None:
        return self.rows.pop(0) if self.rows else None

    def fetchmany(self, size: int | None = None) -> list[tuple]:
        count = size or self.arraysize
        rows, self.rows = self.rows[:count], self.rows[count:]
        return rows

    def fetchall(self) -> list[tuple]:
        rows, self.rows = self.rows, []
        return rows

    def close(self) -> None:
        self.rows = []

    def setinputsizes(self, *args: Any) -> None:
        pass

    def setoutputsize(self, *args: Any) -> None:
        pass


def connect(binding: Any) -> Connection:
    return Connection(binding)


class D1Dialect(SQLiteDialect_pysqlite):
    """SQLAlchemy's SQLite dialect over this driver."""

    driver = "d1"
    supports_statement_cache = True
    # Writes run at commit, so their row counts are unknown when SQLAlchemy asks.
    supports_sane_rowcount = False
    supports_sane_multi_rowcount = False

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        # D1 binds at most 100 parameters per statement.
        self.insertmanyvalues_max_parameters = 100

    @classmethod
    def import_dbapi(cls) -> Any:
        import sys

        return sys.modules[__name__]

    @classmethod
    def get_pool_class(cls, url: Any) -> type[NullPool]:
        return NullPool

    def on_connect(self) -> Callable[[Any], None]:
        # The SQLite dialect registers Python functions here, which D1 cannot run.
        return lambda connection: None

    def get_isolation_level(self, dbapi_connection: Any) -> Any:
        return "SERIALIZABLE"

    def set_isolation_level(self, dbapi_connection: Any, level: Any) -> None:
        pass

    def detect_autocommit_setting(self, dbapi_conn: Any) -> bool:
        return False

    def do_execute(
        self, cursor: Any, statement: str, parameters: Any, context: Any = None
    ) -> None:
        if context is not None and context.execution_options.get("batch"):
            cursor.defer(statement, parameters)
        else:
            cursor.execute(statement, parameters)
