# estate-watch

External watchdog for the estate: a scheduled GitHub Actions workflow that probes the
public surfaces and the laptop heartbeat gist every 30 minutes **from GitHub's side**,
so an alert still fires when the laptop itself is dark (dead, asleep, or offline).

- Redirects are followed and the terminal response is checked. Public surfaces require
  2xx. A declared Cloudflare Access surface must reach its exact Access host (or return
  an Access-specific response header); a generic origin/bot 401 or 403 is not green.
- Laptop heartbeat: a timestamp-only public gist pushed hourly by `estate-pulse.py
  --heartbeat` on the laptop. Stale > 2.5 h or unreachable ⇒ laptop dark.
- Alerting: a deduped `estate-incident` issue (opened after 2 consecutive failed
  probes, commented on recurrence, auto-closed on recovery). GitHub's native
  notifications carry it to phone/email — no extra apps.
- Steady green runs make zero writes.

Tuning lives in `.github/workflows/watch.yml` (probe list, `STALE_HOURS`, cadence).

This repository also owns the local, read-only drift audit. It is deliberately
separate from the reachability watchdog: a green HTTP probe does not prove that
instructions, copied skills, symlinks, repository splits, or registry semantics are
current.

```bash
python3 scripts/estate_drift.py                 # local checks only; no network
python3 scripts/estate_drift.py --network       # also record URL status/redirects
python3 -m unittest discover -s tests
```

The checker never writes or repairs anything. Its declarative inventory is
`config/estate-drift.json`. Expected-public, intentionally gated, intentionally
unpublished, and intentionally retired URLs are different states; a private GitHub
404 is not treated as proof that a repository is missing. Network/DNS status 0 is
`UNVERIFIED`, never evidence that a retired deployment is gone, and exits nonzero.
Installed global skill
copies and symlinks are fail-closed against `config/skill-provenance.json`; every
installed skill must have a versioned source, an exact symlink target, or a pinned
upstream tree digest.

`local-tools/projects-hygiene.sh` is the versioned source for the weekly local audit
wrapper. The scheduled wrapper may write its dated report and a desktop notification,
but it never files tasks or changes repositories: SQLite lint runs without `--failtask`
and the worktree janitor runs with `--auto-safe` (since 2026-09-02: it removes only worktrees that are merged, clean and fully on origin; everything else is listed for a human). Synchronize/check the installed
copies with `scripts/sync-local-tools.sh --install|--check`.

`local-tools/memory-family-merge` folds single memory files into the `family-*.md` files of the memory tree, word for word, when
the always-loaded index nears its load limit (`plan` lists which family each note would join; `apply` appends, checks every
body is present verbatim, archives the originals under `~/data-vaults/claude-memory/merged-<date>/` and rewrites the index).
Which family a note joins, and which notes stay single, is decided by a private rules file that is loaded at run time and
is never kept in this repository. It was run by hand on 2026-11-27 (462 files) and as this tool's first pass on 2026-12-12 (92 files). It needs Jeff's word, a
full copy of the tree first, and no other session writing memory. Test: `python3 local-tools/tests/test_memory_family_merge.py`.

`local-tools/receipts/receipts` gives each sent or received message a receipt: the promises and asks in it, or "none" and a
reason. Code decides what must be read, a model reads one message at a time with no tools, and code checks each quote word for
word. The contract is `local-tools/receipts/CONTRACT.md`. The real config (`~/.claude/bin/receipts.json`) names private paths and
is never kept in this repository. Tests: `python3 -m unittest discover -s tests`; mutants: `local-tools/receipts/tests/mutants.py`.

`local-tools/log-rotate.py` is the versioned source for rotate-with-retention on logs
that grow without bound (board#1125: `/opt/homebrew/var/log/ollama.log` had no rotation
of any kind and is the only record of ollama model usage, so it is copy-truncated and
gzipped with retention, never deleted outright). Targets are a data table at the top of
the file; ollama's is `max_bytes` 64 MB, `keep` 6 generations. `com.jeffpinto.log-rotate`
(launchd/com.jeffpinto.log-rotate.plist) runs it with `--apply` daily; `--dry-run` is the
default with no flags and writes nothing.

A log-recency spec in `~/.claude/failures/sentinel-config.json` may carry `launchd_label`; when that job's plist is
absent from `~/Library/LaunchAgents` the producer was retired on purpose and fleet-sentinel skips the spec instead of
filing "producer has silently stopped" (board#2088: the off-season MLB jobs). `local-tools/tests/test_fleet_sentinel_retired_log.sh`
proves the skip and that unlabelled and live specs still fire.

`local-tools/crash-evidence` keeps what a crash leaves behind
(`launchd/com.jeffpinto.crash-evidence.plist`, at login and hourly at minute 7). It copies new
kernel panic reports and the firmware's `panicmedic` boot-panic stamps to
`~/data-vaults/crash-evidence`, pushes them to `gdw-crypt:data-vaults/crash-evidence/<host>`,
and files one board card per new panic. Why: on 2026-11-18 the Studio panicked, could not boot
and was reinstalled, and no panic report survived to say why. Test:
`local-tools/tests/test_crash_evidence.sh` (stubs nvram, rclone and failtask).

`local-tools/cloudflared-upgrade-watch` is a self-clearing daily job (`launchd/com.jeffpinto.cloudflared-upgrade-watch.plist`,
07:20): it waits for Homebrew to bottle the target cloudflared version named in the plist, upgrades, restarts the
four live tunnel agents one at a time, verifies every tunnel hostname answers and that Cloudflare reports the new
connector version, then removes its own plist and boots itself out. A failure files an `infra` card and leaves the
job to retry tomorrow. `DRY_RUN=1` reports and changes nothing. To watch for the next release, copy the plist back
into `~/Library/LaunchAgents` with the new target and `launchctl bootstrap gui/501` it.

`local-tools/interpreter-lint.py` fails on any `~/Library/LaunchAgents/com.jeff*.plist`, or
any script such a plist launches, that names the python.org framework python
(`/Library/Frameworks/Python.framework`): that build exists on one machine only, and the
2026-09-23 Mac Studio move found 7 plists and 5 launched scripts pinned to it. The portable
pins are the repo's own `.venv` or `/opt/homebrew/bin/python3.12`. fleet-sentinel runs it
4x/day (warn finding `interp-framework-pin:<label>` on the job's project card, `interp-lint-broken`
if the lint itself fails) and the weekly hygiene report prints its output. A deliberate probe line
with a portable fallback carries `# interp-lint: probe` and is counted, not flagged. `launchd/com.jeffpinto.deliverables-sweep.plist` is the
versioned copy of the nightly vault deliverables sweep, on Homebrew 3.12.
