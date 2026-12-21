import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from main import app
from routing.auth import login, reset_password


class FakeLimiter:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.keys = []

    def limit(self, options):
        self.keys.append(options["key"])
        return {"success": self.allowed}


def workers_env(**limiters):
    return SimpleNamespace(**limiters)


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        ffi = ModuleType("pyodide.ffi")
        ffi.run_sync = lambda value: value  # ty: ignore[missing-attribute]
        modules = patch.dict(
            sys.modules, {"pyodide": ModuleType("pyodide"), "pyodide.ffi": ffi}
        )
        modules.start()
        self.addCleanup(modules.stop)
        self.previous_secret = app.secret_key
        app.secret_key = "test-secret"
        self.addCleanup(setattr, app, "secret_key", self.previous_secret)

    def post(self, path, view, form, limiters):
        with app.test_request_context(
            path,
            method="POST",
            data=form,
            headers={"CF-Connecting-IP": "203.0.113.7"},
            environ_overrides={"workers.env": workers_env(**limiters)},
        ):
            return view()

    def test_reset_counts_by_address_and_account(self):
        limiters = {"AUTH_IP_LIMIT": FakeLimiter(), "AUTH_ACCOUNT_LIMIT": FakeLimiter()}
        form = {"email": "Alice@Example.test", "security": "x", "new_password": "y"}
        with (
            patch("routing.auth.sql", SimpleNamespace(session=_EmptySession())),
            patch("routing.auth.render_template", return_value="page"),
        ):
            self.post("/reset_password", reset_password, form, limiters)
        self.assertEqual(limiters["AUTH_IP_LIMIT"].keys, ["reset:ip:203.0.113.7"])
        self.assertEqual(
            limiters["AUTH_ACCOUNT_LIMIT"].keys, ["reset:account:alice@example.test"]
        )

    def test_reset_rejects_when_either_limit_is_exceeded(self):
        form = {"email": "alice@example.test", "security": "x", "new_password": "y"}
        for blocked in ("AUTH_IP_LIMIT", "AUTH_ACCOUNT_LIMIT"):
            limiters = {
                "AUTH_IP_LIMIT": FakeLimiter(),
                "AUTH_ACCOUNT_LIMIT": FakeLimiter(),
            }
            limiters[blocked].allowed = False
            with (
                self.subTest(blocked=blocked),
                patch("routing.auth.sql") as sql,
                patch("routing.auth.render_template", return_value="page"),
            ):
                response = self.post("/reset_password", reset_password, form, limiters)
                self.assertEqual(response[1], 429)
                sql.session.query.assert_not_called()

    def test_login_rejects_when_limit_is_exceeded(self):
        limiters = {
            "AUTH_IP_LIMIT": FakeLimiter(allowed=False),
            "AUTH_ACCOUNT_LIMIT": FakeLimiter(),
        }
        form = {"email": "alice@example.test", "password": "y"}
        with (
            patch("routing.auth.sql") as sql,
            patch("routing.auth.render_template", return_value="page"),
        ):
            response = self.post("/login", login, form, limiters)
        self.assertEqual(response[1], 429)
        sql.session.query.assert_not_called()

    def test_allows_requests_when_the_limiter_fails(self):
        class Broken:
            def limit(self, options):
                raise RuntimeError("unavailable")

        limiters = {"AUTH_IP_LIMIT": Broken(), "AUTH_ACCOUNT_LIMIT": Broken()}
        form = {"email": "alice@example.test", "security": "x", "new_password": "y"}
        with (
            patch("routing.auth.sql", SimpleNamespace(session=_EmptySession())),
            patch("routing.auth.render_template", return_value="page"),
        ):
            self.assertEqual(
                self.post("/reset_password", reset_password, form, limiters), "page"
            )


class _EmptySession:
    def query(self, *args):
        return self

    def filter_by(self, **kwargs):
        return self

    def first(self):
        return None


if __name__ == "__main__":
    unittest.main()
