import io
import unittest

from helpers.app import AppTestCase, FakeLimiter, limiters

from lib.database import add_once
from lib.models import Post, PostComment, PostLike, PostSaved, User, UserFollow


class CommunityAccessTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.add(Post(id="post", user_id="bob", content="original", shares=0))

    def test_only_author_can_edit_or_delete_a_post(self):
        alice, bob = self.browser("alice"), self.browser("bob")
        url = "/community/posts/post"
        self.assertEqual(alice.get(url).status_code, 404)
        self.assertEqual(alice.post(url, data={"content": "changed"}).status_code, 404)
        self.assertEqual(alice.post(f"{url}/delete").status_code, 404)
        self.assertEqual(self.fetch(Post, "post").content, "original")

        self.assertEqual(bob.post(url, data={"content": "updated"}).status_code, 302)
        self.assertEqual(self.fetch(Post, "post").content, "updated")
        self.assertEqual(bob.post(f"{url}/delete").status_code, 302)
        self.assertIsNone(self.fetch(Post, "post"))

    def test_saving_toggles(self):
        browser = self.browser("alice")
        for count in (1, 0):
            browser.post("/community/posts/post/save")
            self.assertEqual(self.db.query(PostSaved).count(), count)
            self.db.rollback()

    def test_a_reaction_answers_the_script_with_its_count(self):
        self.add(PostLike(post_id="post", user_id="bob"))
        browser = self.browser("alice")
        for active, count in ((True, 2), (False, 1)):
            response = browser.post(
                "/community/posts/post/like", headers={"Accept": "application/json"}
            )
            self.assertEqual(response.json, {"active": active, "count": count})
        # Without the script, the form returns to the same post.
        response = browser.post(
            "/community/posts/post/like",
            headers={"Accept": "text/html", "Referer": "http://localhost/community"},
        )
        self.assertEqual(response.headers["Location"], "/community#post-post")

    def test_two_requests_that_both_saw_nothing_add_one_row(self):
        for _ in range(2):
            add_once(self.db, PostLike, post_id="post", user_id="alice")
        self.db.commit()
        like = self.db.query(PostLike).one()
        self.assertEqual((like.post_id, like.user_id), ("post", "alice"))
        self.assertIsNotNone(like.created_at)

    def test_publishing_is_limited(self):
        limiter = FakeLimiter(allowed=False)
        browser = self.browser("alice", **limiters(PUBLISH_LIMIT=limiter))
        response = browser.post("/community/post", data={"content": "hello again"})
        self.assertEqual(response.status_code, 429)
        self.assertIn("hello again", response.text)
        browser.post("/community/posts/post/comment", data={"comment_text": "hi"})
        browser.post("/community/posts/post/share", data={"recipientId": "bob"})
        self.assertEqual(len(limiter.keys), 3)
        self.assertEqual(self.db.query(Post).count(), 1)
        self.assertEqual(self.db.query(PostComment).count(), 0)
        self.assertEqual(self.fetch(Post, "post").shares, 0)

    def test_following_toggles_and_never_targets_yourself(self):
        browser = self.browser("alice")
        browser.post("/profile/alice")
        self.assertEqual(self.db.query(UserFollow).count(), 0)
        browser.post("/community/posts/bob/follow")
        follow = self.db.query(UserFollow).one()
        self.assertEqual((follow.user_id, follow.follower_id), ("bob", "alice"))

    def test_rejects_a_file_that_is_not_an_image(self):
        response = self.browser("alice").post(
            "/community/post",
            data={
                "content": "hello",
                "image": (io.BytesIO(b"<script>alert(1)</script>"), "x.png"),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.db.query(Post).count(), 1)

    def test_content_is_escaped(self):
        self.fetch(Post, "post").content = "<img src=x onerror=alert(1)>"
        self.db.commit()
        page = self.browser("alice").get("/community").text
        self.assertNotIn("<img src=x", page)
        self.assertIn("&lt;img src=x", page)

    def test_feed_is_paged(self):
        self.add(
            *(Post(user_id="bob", content=f"post-{n}", shares=0) for n in range(30))
        )
        browser = self.browser("alice")
        self.assertIn("Older Posts", browser.get("/community").text)
        last = browser.get("/community?page=2").text
        self.assertIn("Newer Posts", last)
        self.assertNotIn("Older Posts", last)


class ProfilePrivacyTests(AppTestCase):
    def test_only_the_owner_sees_their_email_and_birthday(self):
        user = self.fetch(User, "bob")
        user.birthday, user.security = "2000-01-02", "old-secret-answer"
        self.db.commit()
        for viewer, visible in (("alice", False), ("bob", True)):
            page = self.browser(viewer).get("/profile/bob").text
            with self.subTest(viewer=viewer):
                self.assertEqual("bob@example.test" in page, visible)
                self.assertEqual("2 Jan 2000" in page, visible)
                self.assertNotIn("old-secret-answer", page)


if __name__ == "__main__":
    unittest.main()
