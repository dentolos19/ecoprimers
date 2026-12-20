import sqlite3
import unittest
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from lib.models import Base

ROOT = Path(__file__).resolve().parents[1]


class MigrationTests(unittest.TestCase):
    def test_migrations_match_the_models(self):
        """Fails with the differences when a model changes without a migration in `migrations/`."""
        engine = create_engine("sqlite://")
        with engine.connect() as connection:
            for path in sorted((ROOT / "migrations").glob("*.sql")):
                connection.connection.executescript(path.read_text())
            context = MigrationContext.configure(
                connection, opts={"compare_type": True}
            )
            self.assertEqual(compare_metadata(context, Base.metadata), [])
        engine.dispose()

    def test_seed_applies_twice(self):
        connection = sqlite3.connect(":memory:")
        connection.execute("PRAGMA foreign_keys = ON")
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            connection.executescript(path.read_text())
        seed = (ROOT / "scripts" / "seed.sql").read_text()
        connection.executescript(seed)
        connection.executescript(seed)
        self.assertEqual(
            connection.execute("SELECT count(*) FROM products").fetchone()[0], 6
        )
        created = connection.execute("SELECT created_at FROM tasks LIMIT 1").fetchone()[
            0
        ]
        self.assertRegex(created, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        connection.close()


if __name__ == "__main__":
    unittest.main()
