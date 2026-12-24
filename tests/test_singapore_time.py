"""16:00 UTC is midnight in Singapore, so these rows sit on either side of it."""

import io
import unittest
import zipfile
from datetime import UTC, datetime
from unittest.mock import patch

from support import AppTestCase

from lib.clock import SINGAPORE
from lib.enums import TransactionType
from lib.format import as_date, full_date, full_time, relative_time
from lib.models import Event, Transaction
from lib.news import published_on

BEFORE = datetime(2026, 11, 30, 15, 59, 59, tzinfo=UTC)
MIDNIGHT = datetime(2026, 11, 30, 16, tzinfo=UTC)


class SingaporeTimeTests(AppTestCase):
    def add_transactions(self):
        self.add(
            *(
                Transaction(
                    id=name,
                    user_id="alice",
                    type=TransactionType.EARNED,
                    amount=5,
                    description=name,
                    created_at=moment,
                )
                for name, moment in (("before", BEFORE), ("after", MIDNIGHT))
            )
        )

    def test_filters_give_the_day_in_singapore(self):
        self.assertEqual(full_date(BEFORE), "Mon, 30 Nov 2026")
        self.assertEqual(full_date(MIDNIGHT), "Tue, 1 Dec 2026")
        self.assertEqual(full_time(MIDNIGHT), "1 Dec 2026, 00:00 SGT")
        self.assertEqual(
            relative_time(datetime(2020, 1, 1, 16, tzinfo=UTC)), "2 Jan 2020"
        )
        # An event's date is not a moment, so it never moves.
        self.assertEqual(str(as_date("2026-11-30")), "2026-11-30")

    def test_articles_are_dated_in_singapore(self):
        self.assertEqual(published_on("2026-11-30T16:00:00Z"), "2026-12-01")
        for value in (None, "", "soon"):
            self.assertEqual(published_on(value), "")

    def test_points_pages_split_the_months_at_midnight(self):
        self.add_transactions()
        browser = self.browser("alice")
        page = browser.get("/engagement/transactions").text
        self.assertIn("December 2026</h2>", page)
        self.assertIn("November 2026</h2>", page)
        self.assertIn("Tue, 1 Dec 2026", page)
        self.assertIn(
            '["2026-11-30", "2026-12-01"]', browser.get("/transactions/dashboard").text
        )
        export = zipfile.ZipFile(io.BytesIO(browser.get("/transactions/export").data))
        strings = export.read("xl/sharedStrings.xml").decode()
        self.assertIn("30/11/2026", strings)
        self.assertIn("01/12/2026", strings)

    def test_analysis_splits_the_months_at_midnight(self):
        self.add_transactions()
        # The oldest month starts at midnight too: July is in, and the second before it is not.
        self.add(
            *(
                Transaction(
                    user_id="alice",
                    type=TransactionType.EARNED,
                    amount=5,
                    description="d",
                    created_at=moment,
                )
                for moment in (
                    datetime(2026, 6, 30, 15, 59, 59, tzinfo=UTC),
                    datetime(2026, 6, 30, 16, tzinfo=UTC),
                )
            )
        )
        with patch("lib.clock.now") as now:
            now.return_value = datetime(2026, 12, 1, tzinfo=SINGAPORE)
            data = self.browser("admin").get("/api/analysis").json
        counts = {item["month"]: item["count"] for item in data["monthlyTransactions"]}
        self.assertEqual(
            counts,
            {
                "2026-07": 1,
                "2026-08": 0,
                "2026-09": 0,
                "2026-10": 0,
                "2026-11": 1,
                "2026-12": 1,
            },
        )

    def test_an_event_ends_at_midnight(self):
        self.add(
            Event(id="event", title="Cleanup", location="Beach", date="2026-11-30")
        )
        browser = self.browser("alice")
        with patch("lib.clock.now") as now:
            now.return_value = BEFORE.astimezone(SINGAPORE)
            self.assertNotIn("has ended", browser.get("/event/details?id=event").text)
            now.return_value = MIDNIGHT.astimezone(SINGAPORE)
            self.assertIn("has ended", browser.get("/event/details?id=event").text)


if __name__ == "__main__":
    unittest.main()
