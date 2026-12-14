#!/bin/bash
# Tests for local-tools/sec-audit. The vendored skill is replaced by a stub tree
# whose scripts record how they were called, so no model runs and nothing is
# fetched. Everything lives in a temp folder.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="${SEC_AUDIT_TOOL:-$HERE/../sec-audit}"
T="$(mktemp -d "${TMPDIR:-/tmp}/sec-audit-test.XXXXXX")"
trap 'rm -rf "$T"' EXIT
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

# --- stub skill tree -------------------------------------------------------
S="$T/skill"
mkdir -p "$S/delegate" "$S/diff-review" "$S/unit-review"
echo "stub" > "$S/SKILL.md"
cat > "$S/stub.cjs" <<'N'
const fs = require("fs"), path = require("path");
const a = process.argv.slice(2), name = process.env.STUB_NAME;
const arg = (k) => { const i = a.indexOf(k); return i < 0 ? null : a[i + 1]; };
fs.appendFileSync(process.env.CALL_LOG, name + " " + a.join(" ") + "\n");
const put = (f, t) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, t); };
if (name === "build-packet") { if (process.env.PACKET_RC === "10") process.exit(10); put(arg("--out"), "packet"); }
if (name === "run-agents") put(path.join(arg("--replies"), "review.txt"), "{}");
if (name === "gate") process.exit(Number(process.env.GATE_RC || 0));
if (name === "plan-units") {
  const n = Number(process.env.UNITS || 3);
  for (let i = 1; i <= n; i++) put(path.join(arg("--out"), "packets", "u" + String(i).padStart(3, "0") + ".md"), "p");
  put(path.join(arg("--out"), "plan.json"), "{}");
}
if (name === "merge-units") {
  put(path.join(arg("--out"), "findings.json"), "{}");
  if (arg("--check-packets")) put(path.join(arg("--check-packets"), "check-001.md"), "c");
}
if (name === "cross-unit" && !arg("--replies")) put(path.join(arg("--out"), "x001.md"), "x");
if (name === "final-report") { put(path.join(arg("--out"), "FINAL-REPORT.md"), "r"); process.exit(Number(process.env.FINAL_RC || 0)); }
N
for f in delegate/run-agents diff-review/build-packet diff-review/gate unit-review/plan-units \
         unit-review/merge-units unit-review/cross-unit unit-review/final-report; do
  n="$(basename "$f")"
  printf 'process.env.STUB_NAME = "%s"; require("%s/stub.cjs");\n' "$n" "$S" > "$S/$f.cjs"
done
PIN="$(cd "$S" && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -d' ' -f1)"

# --- a throwaway repo with one change on a branch ---------------------------
R="$T/demo-repo"
git init -q "$R" && git -C "$R" config user.email t@example.invalid && git -C "$R" config user.name t
echo one > "$R/a.txt" && git -C "$R" add a.txt && git -C "$R" commit -q -m one
git -C "$R" checkout -q -b change && echo two > "$R/a.txt" && git -C "$R" commit -q -am two

export SEC_AUDIT_SKILL_DIR="$S" SEC_AUDIT_TREE_SHA256="$PIN" SEC_AUDIT_OUT="$T/out" CALL_LOG="$T/calls.log"
fails=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
calls() { grep -c "^$1 " "$CALL_LOG" 2>/dev/null || true; }
reset() { : > "$CALL_LOG"; rm -rf "$T/out"; }

# 1. a tree that does not match its pin runs nothing
reset
SEC_AUDIT_TREE_SHA256=0000 /bin/bash "$TOOL" diff --repo "$R" --base HEAD~1 > "$T/o1" 2>&1; rc=$?
check "1 a wrong pin exits 5" '[ "$rc" = 5 ]'
check "1 a wrong pin starts no script of the skill" '[ ! -s "$CALL_LOG" ]'

# 2. diff: one reviewer, on sonnet, through the claude harness, with both caps; the gate's code comes back
reset
GATE_RC=1 /bin/bash "$TOOL" diff --repo "$R" --base HEAD~1 > "$T/o2" 2>&1; rc=$?
line="$(grep '^run-agents ' "$CALL_LOG")"
check "2 the gate's exit code is the command's exit code" '[ "$rc" = 1 ]'
check "2 exactly one reviewer run" '[ "$(calls run-agents)" = 1 ]'
check "2 reviewer model is sonnet" 'case "$line" in *"--model sonnet "*) true;; *) false;; esac'
check "2 reviewer goes through the claude harness" 'case "$line" in *"--harness claude "*) true;; *) false;; esac'
check "2 reviewer has a turn cap and a spend cap" 'case "$line" in *"--max-turns 20 --max-budget-usd 1.00"*) true;; *) false;; esac'
check "2 output is outside the repo" '[ -z "$(git -C "$R" status --porcelain)" ] && ls "$T/out/demo-repo"/diff-*/review-meta.json >/dev/null 2>&1 || [ -d "$T/out/demo-repo" ]'

# 3. nothing to review: exit 0 and no reviewer
reset
PACKET_RC=10 /bin/bash "$TOOL" diff --repo "$R" --base HEAD~1 > "$T/o3" 2>&1; rc=$?
check "3 an empty change exits 0 with no reviewer" '[ "$rc" = 0 ] && [ "$(calls run-agents)" = 0 ]'

# 4. only sonnet, opus and haiku may review (an allowlist: every other name is refused)
for m in fable best inherit claude-opus-5-5 ""; do
  reset
  SEC_AUDIT_UNIT_MODEL="$m" /bin/bash "$TOOL" diff --repo "$R" --base HEAD~1 > "$T/o4" 2>&1; rc=$?
  if [ -z "$m" ]; then
    check "4 an empty model setting falls back to sonnet" '[ "$rc" = 0 ] && grep -q -- "--model sonnet " "$CALL_LOG"'
  else
    check "4 model '$m' is refused before any reviewer" '[ "$rc" = 6 ] && [ "$(calls run-agents)" = 0 ]'
  fi
done

# 5. plan starts nothing; run stops above the approved agent count; with approval the checkers run on opus
reset
UNITS=12 /bin/bash "$TOOL" plan --repo "$R" > "$T/o5a" 2>&1; rc=$?
check "5 plan prints the count and starts no agent" '[ "$rc" = 0 ] && grep -q "about 14 agents" "$T/o5a" && [ "$(calls run-agents)" = 0 ]'
reset
UNITS=12 /bin/bash "$TOOL" run --repo "$R" > "$T/o5b" 2>&1; rc=$?
check "5 run refuses 14 agents when 10 are approved" '[ "$rc" = 7 ] && [ "$(calls run-agents)" = 0 ]'
reset
UNITS=12 /bin/bash "$TOOL" run --repo "$R" --agents-ok 14 > "$T/o5c" 2>&1; rc=$?
check "5 with approval the audit runs to a final report" '[ "$rc" = 0 ] && [ "$(calls final-report)" = 1 ] && ls "$T/out/demo-repo"/*/FINAL-REPORT.md >/dev/null 2>&1'
check "5 unit reviewers on sonnet, the checker and the cross-unit agent on opus" \
  '[ "$(grep -c "^run-agents .*--model sonnet " "$CALL_LOG")" = 1 ] && [ "$(grep -c "^run-agents .*--model opus " "$CALL_LOG")" = 2 ]'
check "5 every reviewer run carries a turn cap and a spend cap" \
  '[ "$(grep -c "^run-agents .*--max-turns [0-9]* --max-budget-usd [0-9.]*" "$CALL_LOG")" = "$(calls run-agents)" ]'
check "5 the checker and the cross-unit agent get higher turn caps than a unit reviewer (board 2599)" \
  '[ "$(grep "^run-agents .*--model sonnet " "$CALL_LOG" | sed -n "s/.*--max-turns \([0-9]*\) .*/\1/p")" = 20 ] && [ "$(grep "^run-agents .*--model opus .*=== FINDINGS" "$CALL_LOG" | sed -n "s/.*--max-turns \([0-9]*\) .*/\1/p")" -ge 40 ] && [ "$(grep "^run-agents .*--model opus .*=== CROSS-UNIT" "$CALL_LOG" | sed -n "s/.*--max-turns \([0-9]*\) .*/\1/p")" -ge 50 ]'

# 5b. a report with a gap is still a report: exit 3 and a plain warning, never "not written"
reset
FINAL_RC=3 /bin/bash "$TOOL" run --repo "$R" > "$T/o5d" 2>&1; rc=$?
check "5b a report that names a gap exits 3 and says so" '[ "$rc" = 3 ] && grep -q "names a gap" "$T/o5d" && ! grep -q "not written" "$T/o5d"'
reset
FINAL_RC=1 /bin/bash "$TOOL" run --repo "$R" > "$T/o5e" 2>&1; rc=$?
check "5b any other failure of the final report is an error" '[ "$rc" = 2 ] && grep -q "not written" "$T/o5e"'

# 6. the dependency-source fetch is never called
check "6 no call to scan-deps outside comments" '[ "$(grep -v "^ *#" "$TOOL" | grep -c "scan-deps")" = 0 ]'

echo "RESULT fails=$fails"
[ "$fails" -eq 0 ]
