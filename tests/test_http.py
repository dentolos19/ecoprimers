import io
import json
import re
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from helpers.app import AppTestCase

from lib.http import SECURITY_HEADERS
from main import app

ROOT = Path(__file__).resolve().parents[1]


class ResponseTests(AppTestCase):
    def test_every_response_has_the_security_headers_and_is_not_cached(self):
        browser = self.browser("alice")
        for path, status in (
            ("/", 200),
            ("/profile", 200),
            ("/nope", 404),
            ("/api/messages", 403),
            ("/logout", 405),
        ):
            with self.subTest(path=path):
                response = browser.get(path)
                self.assertEqual(response.status_code, status)
                for name, value in SECURITY_HEADERS.items():
                    self.assertEqual(response.headers[name], value)
                self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_static_files_repeat_the_same_headers(self):
        lines = (ROOT / "public" / "_headers").read_text().splitlines()
        headers = dict(
            line.strip().split(": ", 1) for line in lines if line.startswith("  ")
        )
        self.assertEqual(headers, SECURITY_HEADERS)

    def test_csp_restricts_scripts_without_unsafe_inline(self):
        csp = SECURITY_HEADERS["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("unsafe-eval", csp)
        for path in (ROOT / "src" / "templates").rglob("*.html"):
            text = path.read_text()
            for match in re.finditer(r"<script([^>]*)>", text):
                attrs = match.group(1)
                if "src=" in attrs or re.search(
                    r'type="application/(ld\+)?json"', attrs
                ):
                    continue
                self.fail(f"Inline executable <script> found in {path.name}: {attrs!r}")

    def test_a_failure_is_a_generic_500_with_a_structured_log(self):
        secret = "SELECT password FROM users"
        browser = self.browser("alice")
        for path in ("/", "/api/messages?sender_id=alice&receiver_id=bob"):
            log = io.StringIO()
            with (
                self.subTest(path=path),
                redirect_stderr(log),
                patch("routes.home.news.latest", side_effect=RuntimeError(secret)),
                patch("routes.messaging_api.sql", None),
            ):
                response = browser.get(path)
            self.assertEqual(response.status_code, 500)
            self.assertNotIn(secret, response.text)
            record = json.loads(log.getvalue().splitlines()[-1])
            self.assertEqual(record["event"], "request_failed")
            self.assertIn("at", record)
            self.assertNotIn(secret, log.getvalue())

    def test_oversized_uploads_are_rejected(self):
        response = self.browser("alice").post(
            "/community/post",
            data={"content": "x", "image": (io.BytesIO(b"0" * 10_000_000), "x.png")},
        )
        self.assertEqual(response.status_code, 413)


class CrossSiteTests(AppTestCase):
    def test_state_changes_need_this_site(self):
        browser = self.browser("alice")
        del browser.environ_base["HTTP_SEC_FETCH_SITE"]
        for headers, status in (
            ({"Sec-Fetch-Site": "cross-site"}, 403),
            ({"Sec-Fetch-Site": "same-site"}, 403),
            ({"Origin": "https://attacker.example"}, 403),
            ({"Origin": "null"}, 403),
            ({"Referer": "https://attacker.example/localhost"}, 403),
            ({}, 403),
            ({"Origin": "http://localhost"}, 302),
            ({"Referer": "http://localhost/profile"}, 302),
            ({"Sec-Fetch-Site": "same-origin"}, 302),
        ):
            with self.subTest(headers=headers):
                response = browser.post("/profile/bob", headers=headers)
                self.assertEqual(response.status_code, status)

    def test_no_get_route_changes_state(self):
        methods = {
            rule.endpoint: rule.methods or () for rule in app.url_map.iter_rules()
        }
        for endpoint in (
            "logout",
            "toggle_dark_mode",
            "toggle_save",
            "toggle_like",
            "toggle_follow",
            "share_post",
            "community_delete",
            "event_withdraw",
            "redeem_reward",
            "restore_message",
            "delete_message",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertNotIn("GET", methods[endpoint])


class TemplateTests(unittest.TestCase):
    templates = ROOT / "src" / "templates"

    def test_no_template_turns_off_escaping_or_uses_browser_dialogs(self):
        for path in self.templates.rglob("*.html"):
            text = path.read_text()
            with self.subTest(path=path.name):
                self.assertNotRegex(text, r"\|\s*safe\b|autoescape|Markup")
                self.assertNotRegex(text, r"\b(confirm|alert)\(")
                app.jinja_env.get_template(str(path.relative_to(self.templates)))

    def test_forms_only_name_known_routes(self):
        endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}
        for path in self.templates.rglob("*.html"):
            for name in re.findall(
                r"url_for\(\s*['\"](\w+)['\"]\s*[,)]", path.read_text()
            ):
                with self.subTest(path=path.name, name=name):
                    self.assertIn(name, endpoints)


if __name__ == "__main__":
    unittest.main()
