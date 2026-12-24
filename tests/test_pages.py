import io
import unittest
from datetime import UTC, datetime
from unittest.mock import Mock, patch

from support import AppTestCase, FakeLimiter, image_bytes

from lib import weather
from lib.enums import TransactionType
from lib.format import activity, plain_text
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
    UserRole,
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
            if "GET" not in (rule.methods or ()) or rule.endpoint in skipped:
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

    def test_a_finished_task_leads_to_the_next_ones(self):
        self.add(
            Task(id="lamp", name="Lamp", description="d", points=5, criteria="c"),
            Task(id="plant", name="Plant", description="d", points=5, criteria="c"),
            Product(id="bag", name="Tote Bag", points=500, stock=1),
        )
        browser = self.browser("bob", AI_LIMIT=FakeLimiter())
        verdict = {"answer": True, "reasoning": "A lamp that is off."}
        with patch("lib.ai.analyze_image", return_value=verdict):
            page = browser.post(
                "/engagement/tasks/lamp",
                data={"image": (io.BytesIO(image_bytes()), "photo.png")},
            ).text
        self.assertIn("395 more for", page)
        self.assertIn('href="/engagement/tasks/plant"', page)
        # Neither the task just finished nor the one from earlier today is offered again.
        self.assertNotIn('href="/engagement/tasks/lamp"', page)
        self.assertNotIn('href="/engagement/tasks/task"', page)

    def test_points_history_is_grouped_by_month(self):
        earned = "Points rewarded for verifying task: Lights Out."
        self.add(
            *(
                Transaction(
                    user_id="alice",
                    type=TransactionType.EARNED,
                    amount=5,
                    description=earned,
                    created_at=datetime(2026, month, day, tzinfo=UTC),
                )
                for month, day in ((11, 30), (12, 1), (12, 2))
            )
        )
        page = self.browser("alice").get("/engagement/transactions").text
        self.assertEqual(page.count("December 2026</h2>"), 1)
        self.assertLess(page.index("December 2026"), page.index("November 2026"))
        self.assertEqual(page.count("<h3>Lights Out</h3>"), 3)
        self.assertNotIn(earned, page)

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
            if "GET" not in (rule.methods or ()) or rule.endpoint in public:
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

    def test_previews_keep_underscores_and_arithmetic(self):
        self.assertEqual(
            plain_text("my_file_name and 2 * 3 * 4"), "my_file_name and 2 * 3 * 4"
        )
        self.assertEqual(
            plain_text("**bold** _it_ `a_b` [link](https://x.test)"), "bold it a_b link"
        )

    def test_message_previews_strip_markdown_and_keep_html_escaped(self):
        self.add(
            Message(
                sender_id="bob",
                receiver_id="alice",
                message="Bring **a hat** and <script>alert(1)</script>!",
                is_visible=True,
            )
        )
        for path in (
            "/community/messages",
            "/community/search-results?search_query=hat",
        ):
            with self.subTest(path=path):
                page = self.browser("alice").get(path).text
                self.assertIn("Bring a hat", page)
                self.assertNotIn("**a hat**", page)
                self.assertNotIn("<script>alert(1)</script>", page)
                self.assertIn("&lt;script&gt;", page)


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

    def test_administrators_cannot_lock_themselves_out(self):
        browser = self.browser("admin")
        form = {"name": "Admin", "email": "admin@example.test"}
        response = browser.post("/admin/users/admin", data=form | {"role": "user"})
        self.assertEqual(response.status_code, 400)
        browser.post("/admin/users/admin/delete", data={"name": "Admin"})
        self.assertEqual(self.fetch(User, "admin").role, UserRole.ADMIN)

    def test_saving_your_own_account_keeps_you_signed_in_and_says_so(self):
        page = self.browser("admin").post(
            "/admin/users/admin",
            data={"name": "Admin", "email": "new@example.test", "role": "admin"},
            follow_redirects=True,
        )
        self.assertEqual(page.request.path, "/admin/users")
        self.assertIn("Your account was updated.", page.text)

    def test_a_rejected_edit_keeps_what_was_typed(self):
        response = self.browser("admin").post(
            "/admin/users/bob",
            data={"name": "Robert", "email": "not-an-email", "role": "user"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('value="Robert"', response.text)
        self.assertEqual(self.fetch(User, "bob").name, "Bob")

    def test_an_event_needs_a_real_date(self):
        form = {"title": "Cleanup", "description": "d", "location": "Beach"}
        browser = self.browser("admin")
        for date, status in (("2026-02-30", 400), ("soon", 400), ("2026-02-28", 302)):
            with self.subTest(date=date):
                response = browser.post("/admin/events/new", data=form | {"date": date})
                self.assertEqual(response.status_code, status)

    def test_search_takes_long_text_and_symbols_literally(self):
        browser = self.browser("admin")
        for search, found in (("%", False), ("OB@EXAMPLE", True), ("x" * 200, False)):
            with self.subTest(search=search):
                page = browser.get("/admin/users", query_string={"search": search}).text
                self.assertEqual("/admin/users/bob" in page, found)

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
            Event(id="event", title="Cleanup", location="Beach", date="2999-01-01")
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
                weather._reports.clear()
                self.assertIsNone(weather.current("Singapore"))

    def test_the_weather_is_asked_for_once_per_place(self):
        report = {"main": {"temp": 30}, "weather": [{"description": "rain"}]}
        with patch(
            "lib.weather.requests.get",
            return_value=Mock(status_code=200, json=lambda: report),
        ) as get:
            for place in ("Yishun", "Yishun", "Bedok"):
                self.assertEqual(
                    weather.current(place), {"temperature": 30, "description": "rain"}
                )
        self.assertEqual(get.call_count, 2)


class EventTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.add(
            Event(id="past", title="Past", location="Beach", date="2020-01-01"),
            Event(id="next", title="Next", location="Beach", date="2999-01-01"),
        )

    def attendances(self) -> list[str]:
        self.db.rollback()
        return [row.event_id for row in self.db.query(EventAttendee)]

    def test_sign_up_is_once_and_only_before_the_event_ends(self):
        browser = self.browser("alice")
        for event in ("past", "next", "next"):
            browser.post(f"/event/signup?id={event}")
        self.assertEqual(self.attendances(), ["next"])
        self.assertIn("has ended", browser.get("/event/details?id=past").text)

    def test_past_and_upcoming_events_are_apart(self):
        page = self.browser("alice").get("/events").text
        self.assertLess(page.index("Next"), page.index("Past Events"))
        self.assertGreater(
            page.index("/event/details?id=past"), page.index("Past Events")
        )

    def test_a_donation_says_that_nothing_was_charged(self):
        browser = self.browser("alice")
        page = browser.post(
            "/donation", data={"amount": "5"}, follow_redirects=True
        ).text
        self.assertIn("nothing was charged", page)
        self.assertEqual(self.fetch(User, "alice").points, 100)


class ActivityTests(unittest.TestCase):
    def test_splits_what_a_transaction_was_for(self):
        for description, expected in {
            "Points rewarded for verifying task: Lights Out.": (
                "Lights Out",
                "Task completed",
            ),
            "Points deducted by redeeming reward Mr. Cup.": (
                "Mr. Cup",
                "Reward redeemed",
            ),
            "Welcome gift": ("Welcome gift", ""),
            None: ("No description", ""),
        }.items():
            with self.subTest(description=description):
                self.assertEqual(activity(description), expected)


if __name__ == "__main__":
    unittest.main()
