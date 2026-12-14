#!/usr/bin/env python3
"""failtask reads the board alias map from ~/.claude/board-taxonomy, not Claude Code's
~/.claude/todos store (creak 55, board card 2467). Runs real `failtask` in dry-run with a
scratch HOME: the new home is read, the legacy path is only a fallback, and a missing map
is loud. Run: python3 local-tools/tests/test_failtask_alias_home.py"""
import json, os, subprocess, sys, tempfile, unittest
FT = os.environ.get("FAILTASK_PATH") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "failtask"))
MAP = {"aliases": {}, "group_of": {}, "project_options": {}, "group_options": {}}

def run(home):
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "FAILTASK_DRY_RUN": "1"}
    p = subprocess.run([FT, "notes-vault", "alias-home-test"], env=env, capture_output=True, text=True, timeout=60)
    return p.stdout + p.stderr

def put(home, rel):
    d = os.path.join(home, os.path.dirname(rel)); os.makedirs(d, exist_ok=True)
    with open(os.path.join(home, rel), "w") as f:
        json.dump(MAP, f)

class T(unittest.TestCase):
    def test_new_home_read(self):
        with tempfile.TemporaryDirectory() as h:
            put(h, ".claude/board-taxonomy/project-aliases.json")
            self.assertNotIn("alias map", run(h))
    def test_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as h:
            put(h, ".claude/todos/project-aliases.json")
            self.assertNotIn("unreadable", run(h))
    def test_missing_is_loud_and_names_new_home(self):
        with tempfile.TemporaryDirectory() as h:
            out = run(h)
            self.assertIn("unreadable", out)
            self.assertIn("board-taxonomy/project-aliases.json", out)

if __name__ == "__main__":
    unittest.main()
