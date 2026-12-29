#!/usr/bin/env python3
"""The reconcile watch counts only decision cards, and never says "not due" blind.

Run: python3 -m unittest local-tools/tests/test_intent_reconcile_due.py -v
"""
import datetime
import importlib.util
import os
import types
import unittest
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = SourceFileLoader("intent_due", os.path.join(HERE, "..", "intent-reconcile-due.py"))
_spec = importlib.util.spec_from_loader("intent_due", _loader)
due = importlib.util.module_from_spec(_spec)
_loader.exec_module(due)

TODAY = datetime.date(2027, 1, 12)
LAST = datetime.date(2026, 12, 29)


def cards(n_new, tag="lantern", kind="OPEN THREAD:", created="2027-01-05"):
    old = [(i, "2026-10-01", "[other] OPEN THREAD: old %d" % i) for i in range(1, 30)]
    return old + [(1000 + i, created, "[%s] %s new %d" % (tag, kind, i)) for i in range(n_new)]


class VerdictTests(unittest.TestCase):
    def test_nine_new_cards_is_not_due_and_ten_is(self):
        self.assertFalse(due.verdict(cards(9), LAST, TODAY)[0])
        self.assertTrue(due.verdict(cards(10), LAST, TODAY)[0])

    def test_watchdog_cards_do_not_count(self):
        for kind in ("FAILURE:", "STANDING:", "LIVE MODEL:"):
            self.assertFalse(due.verdict(cards(40, kind=kind), LAST, TODAY)[0], kind)

    def test_skipped_engagement_cards_do_not_count(self):
        old = due.SKIP_TAGS
        due.SKIP_TAGS = ("clientx",)
        try:
            self.assertFalse(due.verdict(cards(40, tag="clientx-engagement"), LAST, TODAY)[0])
            self.assertTrue(due.verdict(cards(40, tag="other"), LAST, TODAY)[0])
        finally:
            due.SKIP_TAGS = old

    def test_cards_created_on_or_before_the_last_pass_do_not_count(self):
        self.assertFalse(due.verdict(cards(40, created="2026-12-29"), LAST, TODAY)[0])

    def test_an_old_pass_is_due_with_no_new_cards(self):
        self.assertFalse(due.verdict(cards(0), LAST, LAST + datetime.timedelta(days=59))[0])
        self.assertTrue(due.verdict(cards(0), LAST, LAST + datetime.timedelta(days=60))[0])

    def test_no_pass_on_record_is_due(self):
        self.assertTrue(due.verdict(cards(0), None, TODAY)[0])


class ReadFailureTests(unittest.TestCase):
    def test_a_failed_board_read_raises(self):
        run = lambda *a, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="rate limit")
        with self.assertRaises(RuntimeError):
            due.fetch_open(run=run)

    def test_an_empty_board_raises_rather_than_reading_as_quiet(self):
        run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr="")
        with self.assertRaises(RuntimeError):
            due.fetch_open(run=run)

    def test_rows_parse(self):
        run = lambda *a, **k: types.SimpleNamespace(
            returncode=0, stdout="7\t2027-01-02\t[lantern] OPEN THREAD: a\tb\n", stderr="")
        self.assertEqual(due.fetch_open(run=run), [(7, "2027-01-02", "[lantern] OPEN THREAD: a\tb")])


if __name__ == "__main__":
    unittest.main()
