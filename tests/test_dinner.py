"""Tests for reading the dinner money box. Made-up figures only.
Run with: python3 -m unittest discover tests
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import unittest

_PATH = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "mcas" / "dinner.py"
_SPEC = importlib.util.spec_from_file_location("mcas_dinner", _PATH)
dinner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dinner)


def read(body, status=200):
    return dinner.read_dinner_widget(status, body)


class DinnerWidgetTests(unittest.TestCase):
    def test_amounts(self):
        for body, expected in (
            ("<span>Credit Balance Summary : £ 12.34</span>", 12.34),
            ("<span>Credit Balance Summary : £ -2.50</span>", -2.50),
            ("<span>Credit Balance Summary : -£2.50</span>", -2.50),
            ("<span>Credit Balance Summary : - £2.50</span>", -2.50),
            ("<span>Balance -£2.50</span>", -2.50),
            ("<span>Balance</span><b>&minus;&pound;2.50</b>", -2.50),
            ("<span>Balance</span><b>(£2.50)</b>", -2.50),
            ("<span>Balance</span><b>£(2.50)</b>", -2.50),
            ("<span>Debit Balance £2.50</span>", -2.50),
            ("<span>Balance (today) £2.50</span>", 2.50),
            ("<span>Balance £1,234.56</span>", 1234.56),
            ("<span>Balance £0.00</span>", 0.0),
            ("<p>Spent today £3.10</p><p>Balance £4.20</p>", 4.20),
            ("<p>Balance -£2.50</p><p>Spent today £3.10</p>", -2.50),
            ("<script>var x='£9.99'</script><p>Balance £4.20</p>", 4.20),
        ):
            with self.subTest(body=body):
                self.assertEqual(read(body), {"balance": expected, "status": "ok"})
                self.assertEqual(read(json.dumps(body))["balance"], expected)
                self.assertEqual(read(json.dumps({"d": body}))["balance"], expected)

    def test_json(self):
        self.assertEqual(read('{"Table":[{"DinnerBalance":-2.5,"StudentID":11}]}')["balance"], -2.5)
        self.assertEqual(read('{"Table":[{"DinnerBalance":"-2.50"}]}')["balance"], -2.5)
        self.assertEqual(read(json.dumps(json.dumps({"Balance": 4.2})))["balance"], 4.2)
        self.assertEqual(read("-2.5")["balance"], -2.5)

    def test_unclear_gives_no_figure(self):
        for body, status in (
            ("", "empty"),
            ("null", "empty"),
            ("<div></div>", "empty"),
            ("<p>Not available</p>", "no amount found"),
            ("<p>Balance - £2.50</p>", "sign unclear"),
            ("<p>Balance £1.00</p><p>Balance £2.00</p>", "more than one amount"),
            ("<p>£1.00</p><p>£2.00</p>", "more than one amount"),
            ('{"Table":[{"Balance":1},{"Balance":2}]}', "more than one amount"),
            ('{"Table":[]}', "no amount found"),
            ("0", "no amount found"),
        ):
            with self.subTest(body=body):
                result = read(body)
                self.assertIsNone(result["balance"])
                self.assertEqual(result["status"], status)
        self.assertEqual(read("", 404), {"balance": None, "status": "HTTP 404"})

    def test_unread_text_is_kept_short(self):
        self.assertEqual(len(read("<p>" + "x" * 900 + "</p>")["text"]), 200)


if __name__ == "__main__":
    unittest.main()
