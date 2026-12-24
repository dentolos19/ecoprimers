import unittest

from helpers.app import PASSWORD, AppTestCase

from lib.models import Event, Post, Task

SIGN_IN = {"email": "alice@example.test", "password": PASSWORD}


class SignInReturnTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.add(
            Task(id="walk", name="Walk", description="d", points=5, criteria="c"),
            Event(id="event", title="Cleanup", location="Beach", date="2999-01-01"),
            Post(id="tip", user_id="bob", content="hello", shares=0),
        )

    def landing(self, *paths: str, **credentials) -> str:
        """Opens pages as a visitor, signs in, and returns where the app goes next."""
        browser = self.browser()
        for path in paths:
            browser.get(path)
        response = browser.post("/login", data=credentials or SIGN_IN)
        self.assertEqual(response.status_code, 302)
        return response.headers["Location"]

    def test_opens_the_page_that_asked_for_a_sign_in(self):
        for path in ("/engagement/tasks/walk", "/event/signup?id=event"):
            with self.subTest(path=path):
                self.assertEqual(self.landing(path), path)

    def test_opens_the_latest_page_after_a_failed_attempt(self):
        browser = self.browser()
        browser.get("/engagement/rewards")
        browser.get("/engagement/tasks")
        failed = browser.post("/login", data=SIGN_IN | {"password": "wrong"})
        self.assertEqual(failed.status_code, 401)
        self.assertEqual(
            browser.post("/login", data=SIGN_IN).headers["Location"],
            "/engagement/tasks",
        )

    def test_opens_home_without_a_page_to_return_to(self):
        self.assertEqual(self.landing("/"), "/home")
        # A download would leave the browser on the sign-in page.
        self.assertEqual(self.landing("/transactions/export"), "/home")
        self.assertEqual(self.landing("/events?search=" + "a" * 600), "/home")

    def test_a_form_sent_without_a_session_is_not_a_page_to_return_to(self):
        browser = self.browser()
        browser.post("/event/withdraw", data={"event_id": "event"})
        self.assertEqual(
            browser.post("/login", data=SIGN_IN).headers["Location"], "/home"
        )

    def test_never_leaves_the_site(self):
        for path in (
            "/login?next=https://attacker.example",
            "/login?post=/attacker.example",
            "/login?post=//attacker.example",
            "/community/messages/%0d%0aLocation:%20https:attacker.example",
        ):
            with self.subTest(path=path):
                location = self.landing(path)
                self.assertRegex(location, r"^/(?![/\\])")
                self.assertNotIn("\n", location)

    def test_a_post_reopens_after_signing_in_to_like_it(self):
        self.assertIn(
            'href="/login?post=tip"', self.browser().get("/community/tip").text
        )
        self.assertEqual(self.landing("/login?post=tip"), "/community/tip")

    def test_administrators_are_asked_to_sign_in_first(self):
        admin = SIGN_IN | {"email": "admin@example.test"}
        self.assertEqual(self.landing("/admin/users", **admin), "/admin/users")
        self.assertEqual(self.landing(**admin), "/admin/dashboard")

    def test_signing_out_forgets_the_page(self):
        browser = self.browser()
        browser.get("/engagement/tasks")
        browser.post("/login", data=SIGN_IN)
        browser.post("/logout")
        self.assertEqual(
            browser.post("/login", data=SIGN_IN).headers["Location"], "/home"
        )

    def test_messages_show_once_above_the_form(self):
        page = self.browser().get("/engagement/tasks", follow_redirects=True).text
        self.assertEqual(page.count("Sign in to continue."), 1)
        self.assertIn('role="status">Sign in to continue.</p>', page)


if __name__ == "__main__":
    unittest.main()
