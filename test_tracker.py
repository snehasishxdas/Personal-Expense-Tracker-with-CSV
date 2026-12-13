"""Unit and integration tests for the CLI tracker and web server."""

import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.index import handler as vercel_handler
import expense_tracker
from web_app import ExpenseRequestHandler
from http.server import ThreadingHTTPServer


class ExpenseTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.tmp_dir.name) / "expenses.csv"
        self._orig_file = expense_tracker.FILE
        expense_tracker.FILE = str(self.csv_path)

    def tearDown(self):
        expense_tracker.FILE = self._orig_file
        self.tmp_dir.cleanup()

    def test_creates_csv_header_if_missing_and_persists(self):
        self.assertEqual(expense_tracker.load_expenses(), [])
        expense_tracker.save_expense(
            {
                "date": "2026-11-05",
                "category": "food",
                "description": "Lunch",
                "amount": "120.5",
            }
        )
        self.assertTrue(self.csv_path.exists())
        rows = expense_tracker.load_expenses()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "Food")
        self.assertEqual(rows[0]["amount"], "120.50")

    def test_validation_rejects_bad_dates_and_negative_amounts(self):
        with self.assertRaises(ValueError):
            expense_tracker.validate_date("2026-02-30")
        with self.assertRaises(ValueError):
            expense_tracker.validate_date("12-11-2026")
        with self.assertRaises(ValueError):
            expense_tracker.validate_amount("-45.00")
        with self.assertRaises(ValueError):
            expense_tracker.validate_amount("0")
        with self.assertRaises(ValueError):
            expense_tracker.validate_amount("nan")
        with self.assertRaises(ValueError):
            expense_tracker.validate_description("   ")

    def test_filter_and_summary(self):
        sample = [
            {"date": "2026-11-02", "category": "Food", "description": "Breakfast", "amount": "80"},
            {"date": "2026-11-15", "category": "Travel", "description": "Bus", "amount": "50"},
            {"date": "2026-12-03", "category": "Food", "description": "Dinner", "amount": "240"},
        ]
        for row in sample:
            expense_tracker.save_expense(row)

        rows = expense_tracker.load_expenses()
        self.assertEqual(len(expense_tracker.filter_expenses(rows, category="Food")), 2)
        self.assertEqual(len(expense_tracker.filter_expenses(rows, month="2026-11")), 2)
        self.assertEqual(
            len(expense_tracker.filter_expenses(rows, category="Food", month="2026-12")),
            1,
        )

        summary = expense_tracker.summarize_expenses(rows)
        self.assertEqual(summary["grand_total"], 370.0)
        self.assertEqual(summary["category_totals"]["Food"], 320.0)
        self.assertEqual(summary["biggest_expense"]["description"], "Dinner")

    def test_web_api_roundtrip(self):
        expense_tracker.ensure_csv_exists()
        server = ThreadingHTTPServer(("127.0.0.1", 0), ExpenseRequestHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            # Verify homepage renders
            with urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("Personal Expense Tracker", html)

            # POST a valid expense
            req = Request(
                f"http://127.0.0.1:{port}/api/expenses",
                data=json.dumps(
                    {
                        "date": "2026-12-10",
                        "category": "Study",
                        "description": "Course textbook",
                        "amount": "350.00",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 201)
                created = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(created["expense"]["amount"], "350.00")

            # POST an invalid negative amount -> 400
            bad_req = Request(
                f"http://127.0.0.1:{port}/api/expenses",
                data=json.dumps(
                    {
                        "date": "2026-12-10",
                        "category": "Food",
                        "description": "Invalid",
                        "amount": "-10",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as ctx:
                urlopen(bad_req)
            self.assertEqual(ctx.exception.code, 400)

            # GET filtered expenses
            with urlopen(f"http://127.0.0.1:{port}/api/expenses?month=2026-12") as resp:
                self.assertEqual(resp.status, 200)
                payload = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(payload["expenses"]), 1)
                self.assertEqual(payload["overall_summary"]["grand_total"], 350.0)
                self.assertEqual(payload["storage"], "local-csv")
        finally:
            server.shutdown()
            server.server_close()

    def test_vercel_entrypoint_rewrites_and_ephemeral_tmp_storage(self):
        self.assertTrue(issubclass(vercel_handler, ExpenseRequestHandler))
        tmp_csv = Path(self.tmp_dir.name) / "vercel_tmp_expenses.csv"

        with (
            patch.object(expense_tracker, "FILE", str(expense_tracker.DEFAULT_FILE)),
            patch.object(expense_tracker, "TMP_FILE", tmp_csv),
            patch.dict(os.environ, {"VERCEL": "1"}, clear=False),
        ):
            server = ThreadingHTTPServer(("127.0.0.1", 0), vercel_handler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                # Rewritten GET /api/index?route=expenses
                with urlopen(f"http://127.0.0.1:{port}/api/index?route=expenses") as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(data["storage"], "ephemeral")
                    initial_count = len(data["expenses"])
                    self.assertEqual(data["seed_count"], initial_count)
                    self.assertGreater(initial_count, 0)

                # Rewritten POST /api/index?route=expenses writes to /tmp, not repo CSV
                req = Request(
                    f"http://127.0.0.1:{port}/api/index?route=expenses",
                    data=json.dumps(
                        {
                            "date": "2026-12-13",
                            "category": "Food",
                            "description": "Vercel test coffee",
                            "amount": "95.00",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    self.assertEqual(resp.status, 201)

                # Rewritten GET /api/index?route=csv includes the newly saved row
                with urlopen(f"http://127.0.0.1:{port}/api/index?route=csv") as resp:
                    self.assertEqual(resp.status, 200)
                    csv_text = resp.read().decode("utf-8")
                    self.assertIn("Vercel test coffee", csv_text)

                # Repo seed CSV remains unmodified
                self.assertEqual(
                    len(expense_tracker.load_expenses(expense_tracker.DEFAULT_FILE)),
                    initial_count,
                )
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
