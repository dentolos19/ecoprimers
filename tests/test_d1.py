import sqlite3
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine, exc, literal, select
from sqlalchemy.orm import Session

from lib import d1
from lib.database import add_once, contains, guard
from lib.models import Message, Post, PostLike, Product, User

ROOT = Path(__file__).resolve().parents[1]


class Statement:
    """Mimics a D1 prepared statement, as the Workers SDK wraps it, on a SQLite connection."""

    def __init__(self, database: "Binding", sql: str, params: tuple = ()):
        self.database = database
        self.sql = sql
        self.params = params

    def bind(self, *params):
        return Statement(self.database, self.sql, params)

    def raw(self, options):
        cursor = self.database.connection.execute(self.sql, self.params)
        names = [column[0] for column in cursor.description or ()]
        rows = [list(row) for row in cursor.fetchall()]
        return [names, *rows] if options.get("columnNames") else rows


class Binding:
    """Mimics the D1 binding: reads run alone, and a batch applies all of its statements or none."""

    def __init__(self):
        self.connection = sqlite3.connect(":memory:", isolation_level=None)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.batches: list[list[str]] = []

    def prepare(self, sql: str) -> Statement:
        return Statement(self, sql)

    def batch(self, statements):
        self.batches.append([statement.sql for statement in statements])
        self.connection.execute("BEGIN")
        try:
            for statement in statements:
                self.connection.execute(statement.sql, statement.params)
        except sqlite3.Error as error:
            self.connection.execute("ROLLBACK")
            raise RuntimeError(f"D1_ERROR: {error}") from error
        self.connection.execute("COMMIT")
        return []


class D1Tests(unittest.TestCase):
    def setUp(self):
        ffi = ModuleType("pyodide.ffi")
        ffi.run_sync = lambda value: value  # ty: ignore[missing-attribute]
        self.modules = patch.dict(
            sys.modules, {"pyodide": ModuleType("pyodide"), "pyodide.ffi": ffi}
        )
        self.modules.start()
        self.binding = Binding()
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            self.binding.connection.executescript(path.read_text())
        self.engine = create_engine(
            "sqlite+d1://", creator=lambda: d1.connect(self.binding)
        )
        self.session = Session(self.engine)
        self.session.add_all(
            [
                User(
                    id="alice",
                    email="alice@example.test",
                    name="Alice",
                    password="-",
                    points=100,
                ),
                Product(id="cup", name="Cup", points=60, stock=1),
            ]
        )
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()
        self.modules.stop()

    def points(self) -> int:
        return self.binding.connection.execute(
            "SELECT points FROM users WHERE id = 'alice'"
        ).fetchone()[0]

    def test_commit_sends_writes_as_one_batch(self):
        user = self.session.get(User, "alice")
        assert user is not None
        user.points = User.points + 5
        self.session.add(Product(id="bag", name="Bag", points=10, stock=3))
        self.session.flush()
        # Flushed writes wait for the commit, so D1 has not applied them yet.
        self.assertEqual(self.points(), 100)
        self.session.commit()
        self.assertEqual(self.points(), 105)
        self.assertEqual(len(self.binding.batches[-1]), 2)
        stored = self.binding.connection.execute(
            "SELECT created_at, updated_at FROM products WHERE id = 'bag'"
        ).fetchone()
        self.assertRegex(stored[0], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        self.assertEqual(stored[0], stored[1])

    def test_rollback_discards_pending_writes(self):
        user = self.session.get(User, "alice")
        assert user is not None
        user.points = 0
        self.session.flush()
        self.session.rollback()
        self.session.commit()
        self.assertEqual(self.points(), 100)

    def test_failed_guard_applies_nothing(self):
        guard(
            self.session,
            select(Product.stock).where(Product.id == "cup").scalar_subquery() > 1,
        )
        user = self.session.get(User, "alice")
        assert user is not None
        user.points = User.points - 60
        with self.assertRaises(exc.OperationalError):
            self.session.commit()
        self.session.rollback()
        self.assertEqual(self.points(), 100)

    def test_passing_guard_runs_first_in_the_batch(self):
        guard(
            self.session,
            select(Product.stock).where(Product.id == "cup").scalar_subquery() > 0,
        )
        product = self.session.get(Product, "cup")
        assert product is not None
        product.stock = Product.stock - 1
        self.session.commit()
        self.assertTrue(self.binding.batches[-1][0].startswith("SELECT json(CASE WHEN"))
        self.assertEqual(self.session.get_one(Product, "cup").stock, 0)

    def test_a_row_is_added_once_within_and_across_batches(self):
        self.session.add(Post(id="post", user_id="alice", content="hi", shares=0))
        self.session.commit()
        for _ in range(2):
            for _ in range(2):
                add_once(self.session, PostLike, post_id="post", user_id="alice")
            self.session.commit()
        like = self.session.query(PostLike).one()
        self.assertEqual((like.post_id, like.user_id), ("post", "alice"))
        self.assertIsNotNone(like.created_at.tzinfo)

    def test_text_search_does_not_use_like(self):
        for text, found in (("LIC", 1), ("%", 0), ("a" * 100, 0)):
            query = self.session.query(User).filter(contains(User.name, text))
            self.assertNotIn("LIKE", str(query))
            self.assertEqual(query.count(), found)

    def test_the_latest_message_of_each_conversation(self):
        from routing.messaging import latest_messages

        self.session.add(User(id="bob", email="b@example.test", name="B", password="-"))
        self.session.flush()
        for day, text in ((2, "newest"), (1, "oldest")):
            self.session.add(
                Message(
                    sender_id="bob",
                    receiver_id="alice",
                    message=text,
                    created_at=datetime(2026, 1, day, tzinfo=UTC),
                )
            )
        self.session.commit()
        with patch("routing.messaging.sql", SimpleNamespace(session=self.session)):
            latest = latest_messages("alice")
        self.assertEqual(latest["bob"].message, "newest")
        self.assertEqual(latest["bob"].sent_at, datetime(2026, 1, 2, tzinfo=UTC))

    def test_constraint_errors_surface_at_commit(self):
        self.session.add(User(email="alice@example.test", name="Copy", password="-"))
        with self.assertRaises(exc.IntegrityError):
            self.session.commit()
        self.session.rollback()

    def test_binds_booleans_and_nulls(self):
        self.assertEqual(d1.bindable(True), 1)
        self.assertIsNone(d1.bindable(None))
        user = self.session.get(User, "alice")
        assert user is not None
        self.assertIsNone(user.bio)


class GuardTests(unittest.TestCase):
    def test_sqlite_checks_at_once(self):
        from lib.database import sqlite_engine

        engine = sqlite_engine()
        with Session(engine) as session:
            guard(session, literal(1) > 0)
            with self.assertRaises(exc.OperationalError):
                guard(session, literal(0) > 0)
        engine.dispose()

    def test_returns_rows(self):
        self.assertTrue(d1.returns_rows("  SELECT 1"))
        self.assertTrue(d1.returns_rows("UPDATE users SET points = 1 RETURNING id"))
        self.assertFalse(d1.returns_rows("INSERT INTO users (id) VALUES (?)"))


if __name__ == "__main__":
    unittest.main()
