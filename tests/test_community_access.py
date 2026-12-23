import io
import unittest

from support import AppTestCase

from lib.models import Post, PostSaved, User, UserFollow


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
                self.assertEqual("2000-01-02" in page, visible)
                self.assertNotIn("old-secret-answer", page)


if __name__ == "__main__":
    unittest.main()
