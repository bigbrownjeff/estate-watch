#!/bin/bash
# Proves estate-scan counts a planted secret and files one dated-key-free card, stays quiet on a
# clean repo and under --dry-run, skips SKIP and "_" folders, exits 3 with the tool-missing card when
# gitleaks is absent, counts a known advisory when the network is reachable, and never prints the
# secret. The planted key is generated at run time. Everything lives in a temp folder; the real
# project tree is never read. Runs under /bin/bash 3.2 as launchd does.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOL="${ESTATE_SCAN_TOOL:-$HERE/../estate-scan.sh}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

# Generated at run time: id is AKIA + 16 chars of A-Z2-7 (the alphabet the detector's rule accepts),
# secret is 40 mixed chars. Neither exists as a literal anywhere in this file.
KEYID="AKIA$(python3 -I -c 'import secrets;print("".join(secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") for _ in range(16)))')"
KEYSEC="$(python3 -I -c 'import secrets;print("".join(secrets.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(40)))')"

mkrepo() { # dir [leaky]
  mkdir -p "$1" && git -C "$1" init -q && printf '# repo\n' > "$1/README.md"
  if [ "${2:-}" = leaky ]; then
    printf 'aws_access_key_id = %s\naws_secret_access_key = %s\n' "$KEYID" "$KEYSEC" > "$1/config.env"
  fi
  git -C "$1" add -A && git -C "$1" commit -q -m init
}

cat > "$T/failtask" <<'N'
#!/bin/bash
for a in "$@"; do printf '%s\t' "$a"; done >> "$CARD_LOG"; printf '\n' >> "$CARD_LOG"
N
chmod +x "$T/failtask"
export CARD_LOG="$T/cards.log"

fails=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
# run <name> [args]: scan $T/root-<name>, output to $T/out-<name>, card log reset
run() {
  local n="$1"; shift
  : > "$CARD_LOG"
  ESTATE_SCAN_ROOT="$T/root-$n" ESTATE_SCAN_OUT="$T/out-$n" ESTATE_SCAN_FAILTASK="$T/failtask" \
    /bin/bash "$TOOL" "$@" > "$T/$n.stdout" 2> "$T/$n.stderr"
  echo $?
}
# dedupe key of every filed card, one per line (the argument after --dedupe-key)
keys() { awk -F'\t' '{for(i=1;i<NF;i++) if($i=="--dedupe-key") print $(i+1)}' "$CARD_LOG"; }
leaked() { grep -rqF -e "$KEYID" -e "$KEYSEC" "$@" 2>/dev/null; }

# (1) planted secret: counted, one card, dedupe key has no date, nothing printed
mkrepo "$T/root-leak/leaky" leaky
rc=$(run leak)
rep=$(ls "$T"/out-leak/estate-scan-*.md 2>/dev/null | head -1)
check "1 leaky repo exits 0" '[ "$rc" = 0 ]'
check "1 report row counts the secret (at least 1 finding)" 'grep -Eq "^\| leaky \| [1-9][0-9]* \| " "$rep"'
check "1 exactly one card, for the secret" '[ "$(wc -l < "$CARD_LOG" | tr -d " ")" = 1 ] && [ "$(keys)" = "estate-scan-secrets-leaky" ]'
check "1 dedupe key carries no date" '! keys | grep -Eq "[0-9]{4}|[0-9]{2}-[0-9]{2}"'
check "1 card names the rule id and file only" 'grep -q "aws-access-token config.env " "$CARD_LOG"'
check "1 report holds only allowlisted line shapes" '! grep -Ev "^(# Estate secret and advisory scan, [0-9-]+|Scope: .*|\| Repo \| Secret findings \| Advisories \| Detail \||\|---\|---\|---\|---\||\| [A-Za-z0-9_.-]+ \| ([0-9]+|ERROR) \| [^|]* \| [^|]* \||Repos with ERROR did not complete and are not clean\.|Advisory counts include development dependencies\. An unpinned requirement is matched at its lowest allowed version, so that count is an upper bound\. A requirements file is read as written: packages it pulls in are not checked\.)$" "$rep" | grep -qv "^$"'
check "1 generated secret absent from report, detail, stdout, stderr, cards" '! leaked "$T/out-leak" "$T/leak.stdout" "$T/leak.stderr" "$CARD_LOG"'

# (2) clean repo: no card
mkrepo "$T/root-clean/tidy"
rc=$(run clean)
check "2 clean repo exits 0, reports 0, files no card" '[ "$rc" = 0 ] && [ ! -s "$CARD_LOG" ] && grep -Eq "^\| tidy \| 0 \| " "$T"/out-clean/estate-scan-*.md'

# (3) --dry-run: finds it, files nothing, prints nothing secret
rc=$(run leak --dry-run)
check "3 dry-run files no card but announces it" '[ "$rc" = 0 ] && [ ! -s "$CARD_LOG" ] && grep -q "dry-run: would file card \[estate-scan-secrets-leaky\]" "$T/leak.stdout"'
check "3 dry-run prints no secret" '! leaked "$T/out-leak" "$T/leak.stdout" "$T/leak.stderr"'

# (4) SKIP list and "_" folders are not scanned
mkrepo "$T/root-skip/skipme" leaky; mkrepo "$T/root-skip/_under" leaky; mkrepo "$T/root-skip/tidy"
: > "$CARD_LOG"
ESTATE_SCAN_SKIP="skipme" ESTATE_SCAN_ROOT="$T/root-skip" ESTATE_SCAN_OUT="$T/out-skip" ESTATE_SCAN_FAILTASK="$T/failtask" \
  /bin/bash "$TOOL" > "$T/skip.stdout" 2>&1; rc=$?
check "4 only the one unskipped repo is scanned, no card" '[ "$rc" = 0 ] && grep -q "estate-scan: 1 repos" "$T/skip.stdout" && [ ! -s "$CARD_LOG" ] && ! grep -Eq "skipme|_under" "$T"/out-skip/estate-scan-*.md'

# (5) gitleaks absent: exit 3 and the tool-missing card. The script prepends /opt/homebrew/bin to
# PATH itself, so run a copy with that one export line removed and a PATH that lacks gitleaks.
sed '/^export PATH=/d' "$TOOL" > "$T/scan-nopath.sh"
check "5 setup removed exactly the PATH export" '! grep -q "^export PATH=" "$T/scan-nopath.sh" && [ $(( $(wc -l < "$TOOL") - $(wc -l < "$T/scan-nopath.sh") )) -eq 1 ]'
: > "$CARD_LOG"
PATH="/usr/bin:/bin" ESTATE_SCAN_ROOT="$T/root-clean" ESTATE_SCAN_OUT="$T/out-nogl" ESTATE_SCAN_FAILTASK="$T/failtask" \
  /bin/bash "$T/scan-nopath.sh" > "$T/nogl.stdout" 2> "$T/nogl.stderr"; rc=$?
check "5 gitleaks really is off that PATH" '! PATH="/usr/bin:/bin" command -v gitleaks >/dev/null'
check "5 missing gitleaks exits 3 and files the tool-missing card" '[ "$rc" = 3 ] && [ "$(keys)" = "estate-scan-tool-missing" ] && grep -q "gitleaks" "$T/nogl.stderr"'

# (6) known advisory: needs the network (osv-scanner queries the advisory API)
if curl -s -m 8 -o /dev/null https://api.osv.dev/v1/vulns/GHSA-jf85-cpcp-j695; then
  mkdir -p "$T/root-adv/vuln"
  cat > "$T/root-adv/vuln/package-lock.json" <<'J'
{"name":"t","version":"1.0.0","lockfileVersion":3,"requires":true,"packages":{"":{"name":"t","version":"1.0.0","dependencies":{"lodash":"4.17.15"}},"node_modules/lodash":{"version":"4.17.15","resolved":"https://registry.npmjs.org/lodash/-/lodash-4.17.15.tgz"}}}
J
  mkrepo "$T/root-adv/vuln"
  rc=$(run adv)
  check "6 pinned vulnerable package is counted and one estate-wide advisory card filed" '[ "$rc" = 0 ] && grep -Eq "^\| vuln \| 0 \| [1-9][0-9]* \(" "$T"/out-adv/estate-scan-*.md && [ "$(keys)" = "estate-scan-advisories" ]'
else
  echo "SKIP 6 advisory count (advisory API not reachable from here)"
fi

# (7) a requirements file whose dependency tree cannot be resolved must not end in a
# scanner error. Seen 12 Dec 2026: this pin made osv-scanner exit 127 ("no candidates
# at all for" one of its dependencies) until the scan stopped resolving.
mkdir -p "$T/root-req/treepin"
printf 'arize-phoenix==19.10.0\n' > "$T/root-req/treepin/requirements.txt"
mkrepo "$T/root-req/treepin"
rc=$(run req)
check "7 a requirements pin with an unresolvable tree gets a count, not an ERROR row" '[ "$rc" = 0 ] && grep -Eq "^\| treepin \| 0 \| ([0-9]+ \(|none)" "$T"/out-req/estate-scan-*.md'
check "7 the scanner is called with resolution off (comments do not count)" '[ "$(grep -v "^ *#" "$TOOL" | grep -c -- "osv-scanner scan -r --no-resolve ")" = 1 ]'

echo "RESULT fails=$fails"
[ "$fails" = 0 ]
