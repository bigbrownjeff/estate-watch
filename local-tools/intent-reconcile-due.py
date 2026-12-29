#!/usr/bin/env python3
"""intent-reconcile-due: say when the board's decision cards need a reconcile pass.

A reconcile pass reads every open decision card (open threads, builds, rulings:
everything that is not a watchdog FAILURE) against what happened after it was
filed, closes the settled ones and stamps the rest. It is agent work and costs
millions of tokens, so it runs only when this watch says it is due.

Due when either holds:
  - NEW_LIMIT (10) or more open decision cards were created after the last pass;
  - the last pass is MAX_DAYS (60) or more days old.
Cards whose tag starts with a prefix listed in the local skip file belong to
another session and are not counted.

State: ~/.claude/state/intent-reconcile.json, {"last_pass": "YYYY-MM-DD"},
written by the pass itself with --mark-done. No state file means never run.

Report-only by default (one line, exit 0). --file also files ONE deduped card
when due. Exit 2 when the board cannot be read: never report "not due" blind.
The weekly projects-hygiene run calls it with --file.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

HOME = os.path.expanduser("~")
STATE = os.environ.get("INTENT_RECONCILE_STATE", HOME + "/.claude/state/intent-reconcile.json")
FAILTASK = os.environ.get("FAILTASK", HOME + "/.claude/bin/failtask")
REPO = "bigbrownjeff/board"
NEW_LIMIT = 10
MAX_DAYS = 60
WATCHDOG_KINDS = ("FAILURE", "STANDING", "LIVE MODEL")
SKIP_FILE = os.environ.get("INTENT_RECONCILE_SKIP_FILE", HOME + "/.claude/state/intent-reconcile-skip-tags")


def _skip_tags():
    """Tag prefixes kept out of the count, one per line in a local file (never in this repo)."""
    try:
        return tuple(x.strip() for x in open(SKIP_FILE).read().split() if x.strip())
    except OSError:
        return ()


SKIP_TAGS = _skip_tags()
TITLE = re.compile(r"^\[([a-z0-9-]+)\]\s*(.*)$")


def is_decision_card(title):
    """True for a card a reconcile pass reads: not a watchdog card, not a skipped tag."""
    m = TITLE.match(title or "")
    tag, rest = (m.group(1), m.group(2)) if m else ("", title or "")
    if any(tag.startswith(s) for s in SKIP_TAGS):
        return False
    return not rest.startswith(WATCHDOG_KINDS)


def fetch_open(run=subprocess.run):
    """Every open issue as (number, created YYYY-MM-DD, title). Raises on any failure."""
    out = run(["gh", "api", "repos/%s/issues?state=open&per_page=100" % REPO, "--paginate",
               "-q", ".[] | select(.pull_request | not) | [.number, .created_at[0:10], .title] | @tsv"],
              capture_output=True, text=True, timeout=180)
    if out.returncode != 0:
        raise RuntimeError("gh api failed (%s): %s" % (out.returncode, out.stderr.strip()[-200:]))
    cards = []
    for line in out.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            cards.append((int(parts[0]), parts[1], parts[2]))
    if not cards:
        raise RuntimeError("the board returned no open cards; refusing to call that 'not due'")
    return cards


def last_pass():
    try:
        return datetime.date.fromisoformat(json.load(open(STATE))["last_pass"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def verdict(cards, last, today):
    """(due, new_count, days_since or None, reason)."""
    decision = [c for c in cards if is_decision_card(c[2])]
    if last is None:
        return True, len(decision), None, "no pass on record"
    new = [c for c in decision if c[1] > last.isoformat()]
    days = (today - last).days
    if len(new) >= NEW_LIMIT:
        return True, len(new), days, "%d new decision cards (limit %d)" % (len(new), NEW_LIMIT)
    if days >= MAX_DAYS:
        return True, len(new), days, "last pass %d days ago (limit %d)" % (days, MAX_DAYS)
    return False, len(new), days, "%d new (limit %d), last pass %d days ago (limit %d)" % (
        len(new), NEW_LIMIT, days, MAX_DAYS)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", action="store_true", help="file one deduped card when due")
    ap.add_argument("--mark-done", metavar="YYYY-MM-DD", help="record a finished pass and exit")
    args = ap.parse_args(argv)
    if args.mark_done:
        day = datetime.date.fromisoformat(args.mark_done)
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w") as fh:
            json.dump({"last_pass": day.isoformat()}, fh)
        print("intent-reconcile-due: last pass recorded as %s" % day.isoformat())
        return 0
    try:
        cards = fetch_open()
    except Exception as e:  # noqa: BLE001 - any read failure is the same loud answer
        print("intent-reconcile-due: CANNOT TELL: %s" % e)
        return 2
    due, new, days, reason = verdict(cards, last_pass(), datetime.date.today())
    print("intent-reconcile-due: %s: %s" % ("DUE" if due else "not due", reason))
    if due and args.file:
        subprocess.run([FAILTASK, "infra", "Decision cards are due a reconcile pass",
                        "--detail", "%s. Run the pass on a groundskeeper walk: board-advisor lanes of about 20 "
                        "cards each with a skeptic per lane, coordinator applies the closes over REST and stamps "
                        "the rest, then `intent-reconcile-due.py --mark-done <date>`. Runbook and the saved "
                        "workflow script: ~/Projects/_hygiene/intent-reconcile/README.md." % reason,
                        "--dedupe-key", "intent-reconcile-due", "--severity", "warn"], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
