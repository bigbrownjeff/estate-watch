#!/usr/bin/env python3
"""Mutation battery for receipts: each mutant breaks one contract guard on a copy of the tool, and the
tests in test_receipts.py must go red for it. A mutant that survives is a guard no test watches.

Run: python3 local-tools/receipts/tests/mutants.py            (all mutants, about a minute)
     python3 local-tools/receipts/tests/mutants.py R-16       (the mutants of one rule)
Exit 0 only when every mutant is killed. The tool itself is never changed.
"""
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "receipts")

# (rule, what breaks, exact text in the tool, replacement). Each text must occur exactly once.
MUTANTS = [
    ("R-04", "start date is exclusive", 'm["date"] >= self.since', 'm["date"] > self.since'),
    ("R-04", "baseline ignores the hash", 'self.old.get(m["id"]) != m["hash"]', 'm["id"] not in self.old'),
    ("R-04", "entry dates ignored", 'own = dates(body[:80], year) if s["split"] == "entry" else []', 'own = []'),
    ("R-07", "reader gets tools", '"--tools", "", ', ''),
    ("R-07", "reader runs in our folder", 'cwd=cwd,', 'cwd=None,'),
    ("R-07", "MCP settings load", '"--strict-mcp-config", ', ''),
    ("R-08", "extra keys allowed", 'set(d) != {"items"}', '"items" not in d'),
    ("R-08", "item keys not checked", 'set(i) - {"kind", "owes", "quote", "due"} or ', ''),
    ("R-09", "quotes not checked", 'or norm(q) not in text:', ':'),
    ("R-09", "curly quotes not made equal", '("’", "\'"), ', ''),
    ("R-10", "any reason", 'or n.get("reason") not in REASONS:', ':'),
    ("R-10", "kept needs no words", 'n["reason"] in ("kept", "quoted_old") or n.get("words")', 'n.get("words")'),
    ("R-11", "no second reader on a trigger", 'bool(none and (TRIGGER.search(text) or dates(text, "2000")))', 'False'),
    ("R-11", "unchecked counts as ok", '"unchecked" if self.needs_second(m, r["none"]) and not r.get("second") else "ok"', '"ok"'),
    ("R-11", "sample ignored", '% 100 < self.pct', '% 100 < 0'),
    ("R-12", "second reader replaces the first", 'items, none = items + new,', 'items, none = new or items,'),
    ("R-12", "second items are lost", 'new.append(dict(i, found_by="second"))', 'pass'),
    ("R-09", "a one-word quote is called a false quote", 'raise Refused("%s has fewer than two words" % what)', 'raise Refused("%s is not word for word in the message" % what)'),
    ("R-13", "a run with no valid reading is not exit 2", 'if t and not good:', 'if False:'),
    ("R-13", "budget ignored", 'if spent[0] >= a.max_usd:', 'if False:'),
    ("R-13", "reader failure is skipped", 'raise Stop("the reader gave no valid reply', 'raise Refused("the reader gave no valid reply'),
    ("R-15", "register row not checked", 'return "" if r["register"] in self.rows else', 'return "" if True else'),
    ("R-15", "id inside a longer id", '(?<![0-9a-zA-Z-])R-[0-9a-f]{10}(?![0-9a-zA-Z])', 'R-[0-9a-f]{10}'),
    ("R-15", "covers column ignored", '"%s %s" % (r.get("covers"), r.get("source_ids"))', 'str(r.get("source_ids"))'),
    ("R-16", "path may leave the root", 'not full.startswith(self.root + os.sep) or ', ''),
    ("R-16", "symlink not resolved", 'full = os.path.realpath(os.path.join(self.root, path))', 'full = os.path.normpath(os.path.join(self.root, path))'),
    ("R-16", "proof words not checked", 'if norm(words) not in norm(open(full, encoding="utf-8").read()):', 'if False:'),
    ("R-16", "check trusts the old proof", 'return self.proof_error(m, item, r.get("disposition"), r.get("proof"))', 'return ""'),
    ("R-17", "the promise is its own proof", 'if norm(words) in item["quote"] or item["quote"] in norm(words):', 'if False:'),
    ("R-12", "a nested quote is a new item", "(qa in qb or qb in qa)", "qa == qb"),
    ("R-12", "the longer quote is lost", "items[same[0]] = dict(i, found_by=items[same[0]][\"found_by\"])", "pass"),
    ("R-17", "older proof allowed", 'if m and m["date"] and max(when)', 'if False and max(when)'),
    ("R-17", "undated proof allowed", 'return "the proof file has no date in its path"', 'return ""'),
    ("R-18", "unread does not fail check", 'return 1 if rows else 0', 'return 1 if items else 0'),
    ("R-18", "gone items hidden", 'm, gone = j.msgs.get(mid), mid not in j.msgs', 'm, gone = j.msgs.get(mid), False'),
    ("R-19", "no line cap", 'MAX_LINES = 25', 'MAX_LINES = 250'),
    ("R-19", "unprinted lines become seen", '{k for k, _ in rows[:MAX_LINES]}', '{k for k, _ in rows}'),
    ("R-19", "theirs before ours", 'items.sort(key=lambda x: " owes us" not in x[1])', 'items.sort(key=lambda x: " owes us" in x[1])'),
]
# The builder's unconfirmed ninth break: candidates the selftest is said to catch. Run through --selftest.
SELFTEST = [
    ("R-21", "swapped item id passes", 'if [g["item"] for g in got] != [i["item"] for i in r["items"]]:', 'if False:'),
    ("R-20", "one-source run drops other rows", 'for m in self.owed(every=True):', 'for m in self.owed():'),
]


def mutate(box, old, new):
    src = open(TOOL, encoding="utf-8").read()
    if src.count(old) != 1:
        raise SystemExit("mutant text is not in the tool exactly once: %r" % old)
    path = os.path.join(box, "receipts")
    open(path, "w", encoding="utf-8").write(src.replace(old, new))
    shutil.copy(os.path.join(os.path.dirname(TOOL), "selftest.py"), box)
    return path


def main(only=None):
    survived = []
    for battery, run in ((MUTANTS, "tests"), (SELFTEST, "selftest")):
        for rule, what, old, new in battery:
            if only and rule != only:
                continue
            with tempfile.TemporaryDirectory() as box:
                path = mutate(box, old, new)
                cmd = [sys.executable, os.path.join(HERE, "test_receipts.py"), "-f"] if run == "tests" else \
                    [sys.executable, path, "--selftest"]
                p = subprocess.run(cmd, env=dict(os.environ, RECEIPTS_BIN=path), stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=300)
            print("%s %s %s: %s" % ("KILLED  " if p.returncode else "SURVIVED", run, rule, what))
            if not p.returncode:
                survived.append(what)
    print("mutants: %d survived" % len(survived))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
