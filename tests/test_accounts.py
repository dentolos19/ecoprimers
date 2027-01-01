import re
import unittest
from unittest.mock import patch

from helpers.app import PASSWORD, AppTestCase, FakeLimiter, limiters

from lib import accounts
from lib.models import User, now
from main import app

NEW_PASSWORD = "Different1!"


class SessionTests(AppTestCase):
    def test_cookie_flags(self):
        for base_url, secure in (
            ("https://ecoprimers.test", True),
            ("http://localhost", False),
        ):
            with self.subTest(base_url=base_url):
                response = self.browser().post(
                    "/login",
                    base_url=base_url,
                    data={"email": "alice@example.test", "password": PASSWORD},
                )
                cookie = response.headers["Set-Cookie"]
                self.assertTrue(cookie.startswith("ecoprimers.session="))
                self.assertIn("HttpOnly", cookie)
                self.assertIn("SameSite=Lax", cookie)
                self.assertEqual("Secure" in cookie, secure)

    def test_sign_in_starts_a_new_session_and_keeps_only_the_theme(self):
        browser = self.browser()
        with browser.session_transaction() as session:
            session.update(planted="value", dark_mode=True)
        browser.post(
            "/login", data={"email": "ALICE@example.test", "password": PASSWORD}
        )
        with browser.session_transaction() as session:
            self.assertEqual(session["user_id"], "alice")
            self.assertTrue(session["dark_mode"])
            self.assertNotIn("planted", session)

    def test_a_session_signed_with_only_the_secret_key_is_rejected(self):
        for stamp in ({}, {"stamp": "forged"}):
            browser = self.browser()
            with browser.session_transaction() as session:
                session.update(user_id="admin", **stamp)
            self.assertEqual(browser.get("/admin").status_code, 302)
            self.assertEqual(browser.get("/api/analysis").status_code, 403)

    def test_changing_the_password_or_email_ends_other_sessions(self):
        for change in ({"password": "changed"}, {"email": "new@example.test"}):
            with self.subTest(change=change):
                browser = self.browser("bob")
                self.assertEqual(browser.get("/profile").status_code, 200)
                user = self.fetch(User, "bob")
                before = {name: getattr(user, name) for name in change}
                for name, value in change.items():
                    setattr(user, name, value)
                self.db.commit()
                self.assertEqual(browser.get("/profile").status_code, 302)
                for name, value in before.items():
                    setattr(user, name, value)
                self.db.commit()

    def test_signing_out_needs_a_post(self):
        browser = self.browser("alice")
        self.assertEqual(browser.get("/logout").status_code, 405)
        self.assertEqual(browser.get("/profile").status_code, 200)
        browser.post("/logout")
        self.assertEqual(browser.get("/profile").status_code, 302)

    def test_editing_your_email_keeps_you_signed_in_and_unverifies_it(self):
        self.fetch(User, "alice").email_verified_at = now()
        self.db.commit()
        browser = self.browser("alice")
        browser.post(
            "/profile/edit", data={"email": "alice2@example.test", "name": "Alice"}
        )
        self.assertEqual(browser.get("/profile").status_code, 200)
        user = self.fetch(User, "alice")
        self.assertEqual(user.email, "alice2@example.test")
        self.assertIsNone(user.email_verified_at)

    def test_profile_email_must_be_free(self):
        response = self.browser("alice").post(
            "/profile/edit", data={"email": "BOB@example.test", "name": "Alice"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.fetch(User, "alice").email, "alice@example.test")


class SignUpTests(AppTestCase):
    def sign_up(self, **changes):
        form = {"email": "carol@example.test", "name": "Carol", "password": PASSWORD}
        return self.browser().post("/signup", data=form | changes)

    def test_rejects_invalid_and_taken_details(self):
        for changes in (
            {"email": "not-an-email"},
            {"name": " "},
            {"password": "short1!"},
            {"password": "nouppercase!"},
            {"email": "Alice@Example.test"},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.sign_up(**changes).status_code, 400)
        self.assertEqual(self.db.query(User).count(), 3)

    def test_creates_an_ordinary_unverified_member(self):
        with patch("lib.accounts.generate_password_hash", return_value="hash"):
            response = self.sign_up(role="admin", points="9999")
        self.assertEqual(response.status_code, 302)
        user = self.db.query(User).filter_by(email="carol@example.test").one()
        self.assertEqual((user.role.value, user.points), ("user", 0))
        self.assertIsNone(user.email_verified_at)


class PasswordResetTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.start(
            patch(
                "lib.accounts.generate_password_hash",
                side_effect=lambda password, method: f"hash of {password}",
            )
        )

    def request_link(self, address: str = "alice@example.test"):
        response = self.browser().post("/reset_password", data={"email": address})
        found = re.search(r"/reset_password/[\w.-]+", str(self.send_email.call_args))
        return response, found and found.group()

    def test_link_changes_the_password_once_and_verifies_the_email(self):
        old_session = self.browser("alice")
        _, link = self.request_link()
        assert link is not None
        browser = self.browser()
        self.assertEqual(browser.get(link).status_code, 200)
        self.assertEqual(
            browser.post(link, data={"new_password": "weak"}).status_code, 400
        )
        response = browser.post(link, data={"new_password": NEW_PASSWORD})
        self.assertEqual(response.headers["Location"], "/login")
        user = self.fetch(User, "alice")
        self.assertEqual(user.password, f"hash of {NEW_PASSWORD}")
        self.assertIsNotNone(user.email_verified_at)

        reused = browser.post(link, data={"new_password": "Another1!"})
        self.assertEqual(reused.headers["Location"], "/reset_password")
        self.assertEqual(self.fetch(User, "alice").password, f"hash of {NEW_PASSWORD}")
        self.assertEqual(old_session.get("/profile").status_code, 302)

    def test_link_expires(self):
        _, link = self.request_link()
        with patch.object(accounts, "RESET_LINK_SECONDS", -1):
            response = self.browser().get(link)
        self.assertEqual(response.headers["Location"], "/reset_password")

    def test_answer_does_not_reveal_who_has_an_account(self):
        known, _ = self.request_link()
        self.send_email.reset_mock()
        unknown, link = self.request_link("nobody@example.test")
        self.assertIsNone(link)
        self.send_email.assert_not_called()
        self.assertEqual(
            (known.status_code, known.headers["Location"], known.text),
            (unknown.status_code, unknown.headers["Location"], unknown.text),
        )

    def test_old_security_answer_no_longer_resets_a_password(self):
        self.browser().post(
            "/reset_password",
            data={
                "email": "alice@example.test",
                "security": "",
                "new_password": NEW_PASSWORD,
            },
        )
        self.assertNotIn(NEW_PASSWORD, self.fetch(User, "alice").password)


class GoogleTests(AppTestCase):
    def sign_in(self, **claims):
        profile = {
            "email": "alice@example.test",
            "email_verified": True,
            "name": "A",
        } | claims
        browser = self.browser()
        with patch("routes.auth.google") as google:
            google.auth.authorize_access_token.return_value = {"userinfo": profile}
            browser.get("/login/authorize")
        return browser

    def test_rejects_an_unverified_address(self):
        for verified in (False, None, "true"):
            browser = self.sign_in(email_verified=verified)
            self.assertEqual(browser.get("/profile").status_code, 302)

    def test_first_sign_in_removes_a_password_someone_else_may_have_set(self):
        planted = self.browser("alice")
        browser = self.sign_in()
        self.assertEqual(browser.get("/profile").status_code, 200)
        self.assertEqual(planted.get("/profile").status_code, 302)
        response = self.browser().post(
            "/login", data={"email": "alice@example.test", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 401)

    def test_a_verified_account_keeps_its_password(self):
        user = self.fetch(User, "alice")
        user.email_verified_at = now()
        password = user.password
        self.db.commit()
        self.assertEqual(self.sign_in().get("/profile").status_code, 200)
        self.assertEqual(self.fetch(User, "alice").password, password)

    def test_a_new_account_has_no_usable_password(self):
        self.sign_in(email="dave@example.test")
        user = self.db.query(User).filter_by(email="dave@example.test").one()
        with app.app_context():
            self.assertFalse(accounts.verify_password(user, user.password))
        self.assertIsNotNone(user.email_verified_at)

    def test_is_only_offered_with_its_keys(self):
        for key, offered in (("", False), ("client", True)):
            with patch.dict("os.environ", GOOGLE_CLIENT_ID=key):
                for path in ("/login", "/signup"):
                    page = self.browser().get(path).text
                    self.assertEqual('href="/login/google"' in page, offered)
                if not offered:
                    response = self.browser().get("/login/google")
                    self.assertEqual(response.headers["Location"], "/login")

    def test_a_forged_state_is_rejected(self):
        with app.test_request_context():
            from lib import google

            google.init(app)
        response = self.browser().get("/login/authorize?state=forged&code=x")
        self.assertEqual(response.headers["Location"], "/login")


class RateLimitTests(AppTestCase):
    def post(self, path, bindings, **form):
        browser = self.browser(**bindings)
        return browser.post(
            path, data=form, headers={"CF-Connecting-IP": "203.0.113.7"}
        )

    def test_counts_by_address_and_account(self):
        for path, route in (
            ("/login", "login"),
            ("/signup", "signup"),
            ("/reset_password", "reset"),
        ):
            with self.subTest(path=path):
                bindings = limiters()
                self.post(path, bindings, email="Nobody@Example.test", password="x")
                self.assertEqual(
                    bindings["AUTH_IP_LIMIT"].keys, [f"{route}:ip:203.0.113.7"]
                )
                self.assertEqual(
                    bindings["AUTH_ACCOUNT_LIMIT"].keys,
                    [f"{route}:account:nobody@example.test"],
                )

    def test_rejects_when_either_limit_is_exceeded(self):
        for path in ("/login", "/signup", "/reset_password"):
            for blocked in ("AUTH_IP_LIMIT", "AUTH_ACCOUNT_LIMIT"):
                with self.subTest(path=path, blocked=blocked):
                    bindings = limiters(**{blocked: FakeLimiter(allowed=False)})
                    response = self.post(path, bindings, email="alice@example.test")
                    self.assertEqual(response.status_code, 429)

    def test_a_failing_limiter_allows_the_request(self):
        bindings = limiters(AUTH_IP_LIMIT=None, AUTH_ACCOUNT_LIMIT=None)
        response = self.post(
            "/login", bindings, email="alice@example.test", password=PASSWORD
        )
        self.assertEqual(response.status_code, 302)

    def test_one_address_is_not_flooded_with_reset_emails(self):
        bindings = limiters(EMAIL_LIMIT=FakeLimiter(allowed=False))
        self.post("/reset_password", bindings, email="alice@example.test")
        self.send_email.assert_not_called()


if __name__ == "__main__":
    unittest.main()
