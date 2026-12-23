import unittest
from unittest.mock import Mock, patch

from support import AppTestCase

from lib import weather
from lib.enums import TransactionType
from lib.models import (
    Event,
    EventAttendee,
    Message,
    Post,
    PostComment,
    PostSaved,
    Product,
    Task,
    TaskStatus,
    Transaction,
    User,
    UserFollow,
)
from main import app

IDS = {
    "event": "event",
    "user": "bob",
    "task": "task",
    "product": "product",
    "transaction": "transaction",
}


class PageTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.add(
            Event(id="event", title="Cleanup", location="Beach", date="2026-01-01"),
            Task(id="task", name="Walk", description="d", points=5, criteria="c"),
            Product(id="product", name="Cup", points=5, stock=1),
            Post(id="post", user_id="bob", content="hello", shares=0),
        )
        self.add(
            EventAttendee(event_id="event", user_id="bob"),
            TaskStatus(task_id="task", user_id="bob", completed=True, attempts=1),
            Transaction(
                id="transaction",
                user_id="admin",
                type=TransactionType.EARNED,
                amount=5,
                description="d",
            ),
            PostComment(post_id="post", user_id="alice", message="nice"),
            PostSaved(post_id="post", user_id="admin"),
            UserFollow(user_id="bob", follower_id="admin"),
            Message(
                sender_id="admin", receiver_id="bob", message="hi", is_visible=False
            ),
        )

    def url(self, rule) -> str:
        values = {name: "bob" for name in rule.arguments}
        if "post_id" in values:
            values["post_id"] = "post"
        if "id" in values:
            kind = next((kind for kind in IDS if f"{kind}s" in rule.rule), "user")
            values["id"] = IDS[kind]
        with app.test_request_context():
            return rule.build(values)[1]

    def test_every_page_renders(self):
        """Opens every GET route as an administrator, with the news and weather services down."""
        skipped = {
            "asset",
            "login_authorize",
            "login_google",
            # Only its author can edit a post.
            "community_edit",
        }
        browser = self.browser("admin")
        for rule in app.url_map.iter_rules():
            if "GET" not in rule.methods or rule.endpoint in skipped:
                continue
            url = self.url(rule)
            if rule.rule.startswith("/event/"):
                url += "?id=event"
            if rule.rule == "/api/messages":
                url += "?sender_id=admin&receiver_id=bob"
            with self.subTest(url=url):
                response = browser.get(url, follow_redirects=True)
                self.assertEqual(response.status_code, 200)
                if response.mimetype == "text/html":
                    self.assertEqual(response.text.count("<h1"), 1)
                    self.assertIn("Eco Primers</title>", response.text)

    def test_member_pages_need_a_session_and_admin_pages_an_administrator(self):
        public = {
            "home",
            "news",
            "event_info",
            "community_posted",
            "login",
            "login_google",
            "login_authorize",
            "signup",
            "reset_password",
            "choose_password",
            "asset",
        }
        visitor, member = self.browser(), self.browser("alice")
        for rule in app.url_map.iter_rules():
            if "GET" not in rule.methods or rule.endpoint in public:
                continue
            admin = rule.rule.startswith("/admin") or "analysis" in rule.rule
            clients = [visitor, member] if admin else [visitor]
            for client in clients:
                with self.subTest(url=rule.rule, member=client is member):
                    self.assertIn(
                        client.get(self.url(rule)).status_code, (302, 401, 403)
                    )

    def test_empty_states_render(self):
        self.db.query(PostComment).delete()
        self.db.commit()
        browser = self.browser("alice")
        for url in ("/engagement/transactions", "/community/saved", "/profile"):
            self.assertEqual(browser.get(url).status_code, 200)
        for url in ("/transactions/export", "/transactions/dashboard"):
            self.assertEqual(
                browser.get(url).headers["Location"], "/engagement/transactions"
            )

    def test_analysis_counts_each_month(self):
        data = self.browser("admin").get("/api/analysis").json
        self.assertEqual(data["totalUsers"], 3)
        self.assertEqual(data["monthlyUsers"][-1]["count"], 3)
        self.assertEqual(data["monthlyTransactions"][-1]["count"], 1)


class AdminTests(AppTestCase):
    def test_numbers_must_be_whole_and_not_negative(self):
        browser = self.browser("admin")
        form = {"name": "Cup", "description": "d", "stock": "1"}
        for points in ("abc", "-5", "1.5", ""):
            with self.subTest(points=points):
                response = browser.post(
                    "/admin/products/new", data=form | {"points": points}
                )
                self.assertEqual(response.status_code, 400)
        browser.post("/admin/products/new", data=form | {"points": "5"})
        self.assertEqual(self.db.query(Product).count(), 1)

    def test_a_user_with_activity_is_kept_with_an_explanation(self):
        self.add(Post(user_id="bob", content="hello", shares=0))
        page = self.browser("admin").post(
            "/admin/users/bob/delete", data={"name": "Bob"}, follow_redirects=True
        )
        self.assertIsNotNone(self.fetch(User, "bob"))
        self.assertIn("could not be deleted", page.text)
        self.assertNotIn("FOREIGN KEY", page.text)


class NewsAndWeatherTests(AppTestCase):
    def test_a_failing_service_only_empties_its_section(self):
        self.add(
            Event(id="event", title="Cleanup", location="Beach", date="2026-01-01")
        )
        browser = self.browser()
        for url, text in (
            ("/", "News is not available"),
            ("/news", "News is not available"),
            ("/event/details?id=event", "Weather is not available"),
        ):
            response = browser.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn(text, response.text)

    def test_articles_with_missing_fields_still_show(self):
        articles = [
            {"url": "https://example.test/a", "title": None, "description": None},
            {"url": "javascript:alert(1)", "title": "bad"},
        ]
        answer = Mock(json=lambda: {"articles": articles})
        with patch("lib.news.requests.get", return_value=answer) as get:
            page = self.browser().get("/news").text
            self.browser().get("/news")
        self.assertIn("https://example.test/a", page)
        self.assertNotIn("javascript:", page)
        get.assert_called_once()

    def test_weather_ignores_an_unexpected_answer(self):
        for data in ({}, {"main": {"temp": 30}, "weather": []}, []):
            with patch(
                "lib.weather.requests.get",
                return_value=Mock(status_code=200, json=lambda data=data: data),
            ):
                self.assertIsNone(weather.current("Singapore"))


if __name__ == "__main__":
    unittest.main()
