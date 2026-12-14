#!/usr/bin/env python3
"""handoff-vault-sweep asks the vault of record before calling a handoff missing (board 2600).

The local notes.db trails the remote record, so a handoff already logged showed as missing.
The record is stubbed here; nothing touches the vault.

Run: python3 -m unittest local-tools/tests/test_handoff_vault_sweep_record.py -v
"""
import importlib.util
import json
import os
import types
import unittest
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "handoff-vault-sweep")
_loader = SourceFileLoader("handoff_vault_sweep", SCRIPT)
_spec = importlib.util.spec_from_loader("handoff_vault_sweep", _loader)
hvs = importlib.util.module_from_spec(_spec)
_loader.exec_module(hvs)


def runner(payload, rc=0):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        out = payload if isinstance(payload, str) else json.dumps(payload)
        return types.SimpleNamespace(returncode=rc, stdout=out, stderr="")
    run.calls = calls
    return run


class OnRecordTests(unittest.TestCase):
    def test_found_note_is_covered_and_asked_by_session_id(self):
        run = runner({"found": True, "deleted": False, "id": 1})
        self.assertTrue(hvs.on_record("2026-12-12-x", run))
        self.assertEqual(run.calls[0][-5:], ["notes_vault", "remote", "note-id", "session", "session-2026-12-12-x"])

    def test_not_found_is_missing(self):
        self.assertFalse(hvs.on_record("a", runner({"found": False})))

    def test_deleted_note_is_missing(self):
        self.assertFalse(hvs.on_record("a", runner({"found": True, "deleted": True})))

    def test_unreadable_record_raises_never_guesses(self):
        with self.assertRaises(RuntimeError):
            hvs.on_record("a", runner("not json"))
        with self.assertRaises(RuntimeError):
            hvs.on_record("a", runner({"found": True}, rc=1))


class ConfirmMissingTests(unittest.TestCase):
    def test_drops_stems_the_record_holds(self):
        held = {"b"}
        miss, bad = hvs.confirm_missing(["a", "b", "c"], lambda s: s in held)
        self.assertEqual(miss, ["a", "c"])
        self.assertEqual(bad, [])

    def test_unreadable_counts_as_missing_and_is_reported(self):
        def check(s):
            raise RuntimeError("down")
        miss, bad = hvs.confirm_missing(["a"], check)
        self.assertEqual(miss, ["a"])
        self.assertEqual(bad[0][0], "a")

    def test_main_filters_through_the_record_before_counting(self):
        src = open(SCRIPT).read()
        self.assertLess(src.index("confirm_missing(todo)"), src.index('print(f"missing'))


if __name__ == "__main__":
    unittest.main()
