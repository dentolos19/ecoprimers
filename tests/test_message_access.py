import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from helpers.app import AppTestCase, FakeLimiter, limiters

from lib import socket
from lib.models import Message, Rooms, User
from main import app


class MessageAccessTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.add(
            User(id="carol", email="carol@example.test", name="Carol", password="-"),
            Message(
                id="alice-message",
                sender_id="alice",
                receiver_id="bob",
                message="one",
                is_visible=True,
            ),
            Message(
                id="bob-message",
                sender_id="bob",
                receiver_id="carol",
                message="two",
                is_visible=True,
            ),
        )

    def messages(self, user, sender, receiver):
        return self.browser(user).get(
            f"/api/messages?sender_id={sender}&receiver_id={receiver}"
        )

    def test_message_reads_are_limited_to_the_session_user(self):
        self.assertEqual(self.messages(None, "bob", "carol").status_code, 401)
        self.assertEqual(self.messages("alice", "bob", "carol").status_code, 403)
        found = self.messages("alice", "alice", "bob").json
        self.assertEqual([item["id"] for item in found], ["alice-message"])

    def test_only_the_sender_can_delete_or_restore(self):
        alice = self.browser("alice")
        restore = "/community/messages/deleted/restore"
        self.assertEqual(
            alice.post("/community/messages/carol/bob-message").status_code, 404
        )
        self.assertEqual(
            alice.post(
                restore, data={"message_restoration": "bob-message"}
            ).status_code,
            404,
        )
        self.assertTrue(self.fetch(Message, "bob-message").is_visible)

        alice.post("/community/messages/bob/alice-message")
        self.assertFalse(self.fetch(Message, "alice-message").is_visible)
        for sender, receiver in (("alice", "bob"), ("bob", "alice")):
            item = self.messages(sender, sender, receiver).json[0]
            self.assertEqual(
                (item["id"], item["is_visible"], item["message"]),
                ("alice-message", False, ""),
            )

        alice.post(restore, data={"message_restoration": "alice-message"})
        self.assertEqual(self.messages("bob", "bob", "alice").json[0]["message"], "one")

    def test_sending_uses_the_session_user_and_checks_the_message(self):
        browser = self.browser("alice")
        for body, status in (
            ({"receiver_id": "bob", "content": "hi", "sender_id": "carol"}, 201),
            ({"receiver_id": "nobody", "content": "hi"}, 404),
            ({"receiver_id": "bob", "content": " "}, 400),
            ({"receiver_id": "bob", "content": "x" * 2001}, 400),
            ({"receiver_id": ["bob"], "content": "hi"}, 400),
            ([], 400),
        ):
            with self.subTest(body=str(body)[:60]):
                response = browser.post("/api/messages", json=body)
                self.assertEqual(response.status_code, status)
                if status == 201:
                    self.assertEqual(response.json["sender_id"], "alice")

    def test_unknown_member_is_not_found(self):
        response = self.browser("alice").get("/community/messages/nobody")
        self.assertEqual(response.status_code, 404)

    def test_the_list_shows_the_latest_visible_message_and_writes_nothing(self):
        self.add(
            Message(
                sender_id="bob",
                receiver_id="alice",
                message="newest",
                created_at=datetime(2999, 1, 1, tzinfo=UTC),
            ),
            Message(
                sender_id="bob",
                receiver_id="alice",
                message="deleted",
                is_visible=False,
                created_at=datetime(2999, 1, 2, tzinfo=UTC),
            ),
        )
        page = self.browser("alice").get("/community/messages").text
        self.assertIn("newest", page)
        for text in ("deleted</span>", ">one<", ">two<"):
            self.assertNotIn(text, page)
        self.browser("alice").get("/community/messages/carol")
        self.db.rollback()
        self.assertEqual(self.db.query(Rooms).count(), 0)

    def test_search_takes_long_text_and_symbols_literally(self):
        browser = self.browser("alice")
        for query, found in (("ON", True), ("%", False), ("o" * 200, False)):
            with self.subTest(query=query):
                page = browser.get(
                    "/community/search-results", query_string={"search_query": query}
                ).text
                self.assertEqual("/community/messages/bob" in page, found)

    def test_sending_is_limited(self):
        browser = self.browser(
            "alice", **limiters(PUBLISH_LIMIT=FakeLimiter(allowed=False))
        )
        response = browser.post(
            "/api/messages", json={"receiver_id": "bob", "content": "hello"}
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.db.query(Message).count(), 2)


class SocketTests(AppTestCase):
    def authorize(self, user, receiver="bob", **changes):
        headers = {"Upgrade": "websocket", "Origin": "http://localhost"} | changes
        headers = {name: value for name, value in headers.items() if value}
        browser = self.browser(user)
        with browser.session_transaction() as session:
            data = dict(session)
        with (
            app.test_request_context(f"/ws/dm/{receiver}", headers=headers),
            patch("lib.accounts.session", data),
        ):
            return socket.authorize()

    def test_only_a_signed_in_member_on_this_site_connects(self):
        self.assertEqual(self.authorize("alice"), (101, "alice", "bob"))
        self.assertEqual(self.authorize(None)[0], 401)
        self.assertEqual(self.authorize("alice", receiver="nobody")[0], 404)
        self.assertEqual(self.authorize("alice", Origin=None)[0], 403)
        self.assertEqual(
            self.authorize("alice", Origin="https://attacker.example")[0], 403
        )
        self.assertEqual(self.authorize("alice", Upgrade=None)[0], 426)

    def test_both_members_share_a_room(self):
        self.assertEqual(socket.room_key("a", "b"), socket.room_key("b", "a"))


if __name__ == "__main__":
    unittest.main()
