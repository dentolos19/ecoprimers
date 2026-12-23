import io
import json
import re
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy.exc import OperationalError
from support import AppTestCase, FakeLimiter, image_bytes, limiters

from lib.ai import AIUnavailable
from lib.enums import TransactionType
from lib.models import Product, Task, TaskStatus, Transaction, User
from routing.engagement import test_secret_key


class EngagementTestCase(AppTestCase):
    def points(self) -> int:
        return self.fetch(User, "alice").points

    def transactions(self) -> list[Transaction]:
        self.db.rollback()
        return self.db.query(Transaction).all()


class RewardRedemptionTests(EngagementTestCase):
    def setUp(self):
        super().setUp()
        self.add(Product(id="item", name="Reward", points=60, stock=2))
        self.secret = self.start(
            patch("routing.engagement.env.get", return_value="test-secret")
        )
        self.answer = {
            "success": True,
            "action": "redeem-reward",
            "hostname": "localhost",
        }
        self.start(
            patch(
                "routing.engagement.requests.post",
                side_effect=lambda *args, **options: SimpleNamespace(
                    ok=True, json=lambda: self.answer
                ),
            )
        )

    def redeem(self, **form):
        form = {"cf-turnstile-response": "token", "reward_cost": "-500"} | form
        response = self.browser("alice").post("/engagement/redeem/item", data=form)
        self.assertEqual(response.status_code, 302)

    def test_uses_stored_price_and_prevents_insufficient_redemption(self):
        for _ in range(2):
            self.redeem()
            self.assertEqual(self.points(), 40)
            self.assertEqual(self.fetch(Product, "item").stock, 1)
            transaction = self.transactions()
            self.assertEqual([item.amount for item in transaction], [60])

    def test_needs_a_valid_turnstile_answer(self):
        self.redeem(**{"cf-turnstile-response": ""})
        for change in (
            {"success": False},
            {"action": "other"},
            {"hostname": "attacker.example"},
        ):
            with self.subTest(change=change), patch.dict(self.answer, change):
                self.redeem()
        self.assertEqual(self.points(), 100)

    def test_test_secret_skips_action_and_hostname_checks(self):
        self.answer = {"success": True, "hostname": "example.com"}
        for secret, points in (("test-secret", 100), (test_secret_key, 40)):
            self.secret.return_value = secret
            self.redeem()
            self.assertEqual(self.points(), points)

    def test_rejects_negative_stored_price(self):
        self.fetch(Product, "item").points = -1
        self.db.commit()
        self.redeem()
        self.assertEqual(self.points(), 100)
        self.assertEqual(self.transactions(), [])


class TaskRewardTests(EngagementTestCase):
    def setUp(self):
        super().setUp()
        self.add(
            Task(
                id="task",
                name="Task",
                description="Description",
                points=20,
                criteria="Criteria",
            )
        )
        self.analyze = self.start(
            patch(
                "routing.engagement.ai.analyze_image",
                return_value={"answer": True, "reasoning": "ok"},
            )
        )

    def verify(self, image: bytes | None = None, bindings=None):
        return self.browser("alice", **(bindings or {})).post(
            "/engagement/tasks/task",
            data={"image": (io.BytesIO(image or image_bytes()), "image.png")},
        )

    def test_a_task_rewards_once_a_day(self):
        self.assertEqual(self.verify().status_code, 200)
        self.assertEqual(self.points(), 120)
        self.assertEqual(self.verify().status_code, 302)
        self.assertEqual(self.points(), 120)
        self.assertEqual([item.amount for item in self.transactions()], [20])
        # The second attempt does not pay for another AI request.
        self.analyze.assert_called_once()

        status = self.db.query(TaskStatus).one()
        status.updated_at = status.updated_at.replace(year=2020)
        self.db.commit()
        # The next day needs a new photo.
        self.verify()
        self.assertEqual(self.points(), 120)
        self.verify(image_bytes(color="green"))
        self.assertEqual(self.points(), 140)
        self.assertEqual(self.db.query(TaskStatus).one().attempts, 2)

    def test_already_rewarded_redirects_without_needing_an_image(self):
        self.assertEqual(self.verify().status_code, 200)
        response = self.browser("alice").post("/engagement/tasks/task")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/engagement/tasks")

    def test_daily_reset_follows_singapore_midnight(self):
        self.add(
            TaskStatus(
                task_id="task",
                user_id="alice",
                completed=True,
                attempts=1,
                updated_at=datetime(2026, 12, 23, 15, 59, 59, tzinfo=UTC),
            )
        )
        from main import app
        from routing.engagement import SINGAPORE, tasks_rewarded_today

        with app.app_context(), patch("routing.engagement.datetime") as mock_datetime:
            # 2026-12-23 23:59:59 SGT (still same day in Singapore)
            mock_datetime.now.side_effect = lambda tz=None: datetime(
                2026, 12, 23, 15, 59, 59, tzinfo=UTC
            ).astimezone(tz or SINGAPORE)
            self.assertEqual(tasks_rewarded_today("alice"), {"task"})

            # 2026-12-24 00:00:00 SGT (new day in Singapore, even though still Dec 23 in UTC)
            mock_datetime.now.side_effect = lambda tz=None: datetime(
                2026, 12, 23, 16, 0, 0, tzinfo=UTC
            ).astimezone(tz or SINGAPORE)
            self.assertEqual(tasks_rewarded_today("alice"), set())

    def test_a_photo_earns_points_once_for_everyone(self):
        self.add(
            Task(id="other", name="Other", description="d", points=50, criteria="c")
        )
        self.verify()
        for user, task in (("alice", "other"), ("bob", "task")):
            with self.subTest(user=user, task=task):
                response = self.browser(user).post(
                    f"/engagement/tasks/{task}",
                    data={"image": (io.BytesIO(image_bytes()), "copy.png")},
                    follow_redirects=True,
                )
                self.assertIn("already earned points", response.text)
        self.assertEqual(self.points(), 120)
        self.assertEqual(self.fetch(User, "bob").points, 100)
        # A reused photo does not pay for another AI request.
        self.analyze.assert_called_once()

    def test_simultaneous_uses_of_a_photo_reward_once(self):
        def finish_another_first(*args):
            self.analyze.side_effect = None
            self.browser("bob").post(
                "/engagement/tasks/task",
                data={"image": (io.BytesIO(image_bytes()), "copy.png")},
            )
            return {"answer": True}

        self.analyze.side_effect = finish_another_first
        self.verify()
        self.assertEqual(self.points() + self.fetch(User, "bob").points, 220)
        self.assertEqual(len(self.transactions()), 1)

    def test_simultaneous_verifications_reward_once(self):
        def finish_another_first(*args):
            self.analyze.side_effect = None
            self.verify()
            return {"answer": True}

        self.analyze.side_effect = finish_another_first
        self.verify()
        self.assertEqual(self.points(), 120)

    def test_only_a_json_true_is_accepted(self):
        for answer in (False, "false", "true", 1, None):
            with self.subTest(answer=answer):
                self.analyze.return_value = {"answer": answer}
                self.assertIn("Task Not Accepted", self.verify().text)
        self.assertEqual(self.points(), 100)

    def test_rejected_requests_redirect_to_a_local_path_without_an_ai_request(self):
        for image, bindings in (
            (b"not an image", None),
            (None, limiters(AI_LIMIT=FakeLimiter(allowed=False))),
        ):
            response = self.verify(image, bindings)
            self.assertEqual(response.headers["Location"], "/engagement/tasks/task")
        self.analyze.assert_not_called()

    def test_an_outage_changes_nothing(self):
        self.analyze.side_effect = AIUnavailable
        self.assertEqual(self.verify().status_code, 302)
        self.assertEqual(self.points(), 100)

    def test_a_failed_commit_gives_no_points(self):
        failure = OperationalError("statement", {}, Exception("failed"))
        with patch("sqlalchemy.orm.Session.commit", side_effect=failure):
            self.assertEqual(self.verify().status_code, 302)
        self.assertEqual(self.points(), 100)
        self.assertEqual(self.transactions(), [])


class PointsDashboardTests(EngagementTestCase):
    def test_redeemed_points_are_not_counted_as_earned(self):
        for amount, kind, day in (
            (100, TransactionType.EARNED, 1),
            (50, TransactionType.EARNED, 2),
            (30, TransactionType.REDEMPTION, 2),
            (999, TransactionType.DONATION, 3),
        ):
            self.add(
                Transaction(
                    user_id="alice",
                    type=kind,
                    amount=amount,
                    description="d",
                    created_at=datetime(2026, 1, day, tzinfo=UTC),
                )
            )
        page = self.browser("alice").get("/transactions/dashboard").text
        chart = re.search(
            r'id="transaction-chart-data"[^>]*>(.*?)</script>', page, re.DOTALL
        )
        assert chart is not None
        self.assertEqual(
            json.loads(chart[1]),
            {
                "days": ["2026-01-01", "2026-01-02"],
                "earned": [100, 50],
                "redeemed": [0, 30],
                # It ends at the 100 points the member holds now.
                "balances": [80, 100],
            },
        )


if __name__ == "__main__":
    unittest.main()
