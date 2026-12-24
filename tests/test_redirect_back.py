import unittest

from lib.http import is_web_url, redirect_back
from main import app


class RedirectBackTests(unittest.TestCase):
    def test_only_redirects_to_local_paths(self):
        cases = [
            ("http://localhost/community?tab=saved", "/community?tab=saved"),
            ("https://attacker.example/", "/home"),
            ("http://localhost//attacker.example", "/home"),
            ("http://localhost/\\attacker.example", "/home"),
            (None, "/home"),
        ]
        for referrer, expected in cases:
            headers = {"Referer": referrer} if referrer else {}
            with (
                self.subTest(referrer=referrer),
                app.test_request_context("/", headers=headers),
            ):
                self.assertEqual(redirect_back("/home").headers["Location"], expected)


class WebUrlTests(unittest.TestCase):
    def test_only_accepts_absolute_web_links(self):
        cases = [
            ("https://www.bbc.com/news/article", True),
            ("HTTP://example.test/path", True),
            ("javascript:alert(1)", False),
            (" JavaScript:alert(1)", False),
            ("data:text/html,<script>alert(1)</script>", False),
            ("//attacker.example", False),
            ("/relative", False),
            ("http://[invalid", False),
            (None, False),
        ]
        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(is_web_url(url), expected)


if __name__ == "__main__":
    unittest.main()
