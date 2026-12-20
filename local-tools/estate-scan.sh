#!/bin/bash
# estate-scan: weekly deterministic secret (gitleaks) and dependency-advisory (osv-scanner)
# scan over every git repo directly under ESTATE_SCAN_ROOT. Report holds counts and
# locations only, never a secret value. Exit: 0 ok (findings are reported, not failures),
# 2 a repo scan errored, 3 a scanner binary is missing.
#   estate-scan.sh [--full] [--dry-run]
set -u
set -o pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

ROOT="${ESTATE_SCAN_ROOT:-$HOME/Projects}"
OUT="${ESTATE_SCAN_OUT:-$HOME/Projects/_hygiene}"
SINCE="${ESTATE_SCAN_SINCE_DAYS:-8}"
SKIP="${ESTATE_SCAN_SKIP:-}"
FAILTASK="${ESTATE_SCAN_FAILTASK:-$HOME/.claude/bin/failtask}"
full=0; dry=0
for a in "$@"; do
  case "$a" in
    --full) full=1 ;;
    --dry-run) dry=1 ;;
    *) echo "usage: estate-scan.sh [--full] [--dry-run]" >&2; exit 64 ;;
  esac
done

file_card() { # title detail dedupe-key
  if [ "$dry" -eq 1 ]; then echo "dry-run: would file card [$3] $1"; return 0; fi
  # shellcheck disable=SC2086
  $FAILTASK estate-watch "$1" --detail "$2" --dedupe-key "$3" >/dev/null 2>&1 \
    || echo "warning: card filing failed for $3" >&2
}

missing=""
command -v gitleaks >/dev/null 2>&1 || missing="$missing gitleaks"
command -v osv-scanner >/dev/null 2>&1 || missing="$missing osv-scanner"
command -v python3 >/dev/null 2>&1 || missing="$missing python3"
if [ -n "$missing" ]; then
  echo "estate-scan: required tool missing:$missing" >&2
  file_card "estate-scan cannot run: tool missing:$missing" "Install the missing tool(s) with Homebrew; the weekly secret and advisory scan did not run." "estate-scan-tool-missing"
  exit 3
fi

today=$(date +%Y-%m-%d)
detail_dir="$OUT/estate-scan-detail"
report="$OUT/estate-scan-$today.md"
mkdir -p "$OUT" "$detail_dir" || { echo "estate-scan: cannot create $OUT" >&2; exit 2; }
chmod 700 "$detail_dir" 2>/dev/null
tmp=$(mktemp -d "${TMPDIR:-/tmp}/estate-scan.XXXXXX") || exit 2
trap 'rm -rf "$tmp"' EXIT
umask 077

# Print "<count>" of gitleaks findings, and append "rule file short-commit line" lines to $2.
gl_summary() { python3 -I - "$1" "$2" <<'PY'
import json, re, sys
try:
    d = json.load(open(sys.argv[1])) or []
except Exception:
    print(-1); sys.exit(0)
# A value whose own field name says it is a digest (key_sha256, body_sha1) is not a credential.
digest = re.compile(r'^["\']?\w*sha(1|256|384|512)\w*["\']?\s*[:=]', re.I)
kept = [f for f in d if not (f.get("RuleID") == "generic-api-key" and digest.match(f.get("Match") or ""))]
with open(sys.argv[2], "w") as o:
    for f in kept:
        o.write("%s %s %s:%s\n" % (f.get("RuleID"), f.get("File"), (f.get("Commit") or "")[:8], f.get("StartLine")))
    if len(kept) < len(d):
        o.write("skipped %d digest-labelled value(s)\n" % (len(d) - len(kept)))
print(len(kept))
PY
}
# Print "<total> <critical> <high> <medium> <low> <unknown>" of osv advisory groups.
osv_summary() { python3 -I - "$1" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1])) or {}
except Exception:
    print("-1 0 0 0 0 0"); sys.exit(0)
seen = {}
for r in d.get("results") or []:
    for p in r.get("packages") or []:
        pk = (p.get("package") or {}).get("name")
        for g in p.get("groups") or []:
            ids = ",".join(sorted(g.get("ids") or []))
            seen[(pk, ids)] = g.get("max_severity")
b = [0, 0, 0, 0, 0]
for s in seen.values():
    try:
        x = float(s)
        b[0 if x >= 9 else 1 if x >= 7 else 2 if x >= 4 else 3] += 1
    except (TypeError, ValueError):
        b[4] += 1
print(len(seen), *b)
PY
}

mode_txt="last ${SINCE} days"; [ "$full" -eq 1 ] && mode_txt="full history"
rows=""; errors=0; nrepos=0; adv_repos=0; adv_names=""
for d in "$ROOT"/*/; do
  [ -d "$d" ] || continue
  name=$(basename "$d")
  case "$name" in _*) continue ;; esac
  case " $SKIP " in *" $name "*) continue ;; esac
  [ -e "$d/.git" ] || continue
  nrepos=$((nrepos + 1))
  rj="$tmp/$name.gl.json"; lines="$tmp/$name.lines"
  : > "$lines"
  secrets="ERROR"; adv="none"; err=""
  # gitleaks: --exit-code 0 so a nonzero exit is a scanner error, not "findings"
  if [ "$full" -eq 1 ]; then
    gitleaks git --redact --no-banner --exit-code 0 --report-format json --report-path "$rj" "$d" >"$tmp/gl.out" 2>&1
  else
    gitleaks git --redact --no-banner --exit-code 0 --report-format json --report-path "$rj" \
      --log-opts="--all --since=${SINCE}.days" "$d" >"$tmp/gl.out" 2>&1
  fi
  grc=$?
  if [ "$grc" -ne 0 ]; then
    err="gitleaks exit $grc"
  else
    [ -s "$rj" ] || echo "[]" > "$rj"
    n=$(gl_summary "$rj" "$lines")
    if [ "$n" -lt 0 ] 2>/dev/null; then err="gitleaks report unreadable"; else secrets="$n"; fi
  fi
  detail="$detail_dir/$today-$name.json"
  if [ -s "$rj" ]; then cp "$rj" "$detail"; chmod 600 "$detail"; fi

  # osv-scanner, only when a lockfile it understands exists
  lock=$(find "$d" -maxdepth 4 \( -name node_modules -o -name .venv -o -name venv -o -name .git \) -prune -o -type f \
    \( -name package-lock.json -o -name pnpm-lock.yaml -o -name yarn.lock -o -name uv.lock -o -name poetry.lock \
       -o -name requirements.txt -o -name Cargo.lock -o -name go.mod \) -print 2>/dev/null | head -1)
  if [ -n "$lock" ]; then
    oj="$tmp/$name.osv.json"
    # Offline matching: the advisory databases are downloaded and the comparison
    # runs here, so no repo's dependency list leaves this machine.
    # --no-resolve: a requirements file is read as written. Resolving what it pulls
    # in asks a public service about each package, and with no network it fails
    # outright (exit 127) when a requirement has no pinned version.
    osv-scanner scan -r --no-resolve --offline-vulnerabilities --download-offline-databases \
      --format json --output-file "$oj" "$d" >"$tmp/osv.out" 2>&1
    orc=$?
    case "$orc" in
      0|1)
        if [ -s "$oj" ]; then
          read -r o_tot o_c o_h o_m o_l o_u <<<"$(osv_summary "$oj")"
          if [ "$o_tot" -lt 0 ]; then err="${err:+$err; }osv report unreadable"
          else
            adv="$o_tot (C$o_c H$o_h M$o_m L$o_l unrated $o_u)"; advn="$o_tot"
            cp "$oj" "$detail_dir/$today-$name.osv.json"; chmod 600 "$detail_dir/$today-$name.osv.json"
          fi
        fi ;;
      128) adv="none (no packages found)" ;;
      *) err="${err:+$err; }osv-scanner exit $orc" ;;
    esac
  else
    adv="n/a (no lockfile)"
  fi
  advn=${advn:-0}

  if [ -n "$err" ]; then
    errors=$((errors + 1))
    rows="$rows| $name | ERROR | $adv | $err |"$'\n'
  else
    rows="$rows| $name | $secrets | $adv | \`$(basename "$detail_dir")/$today-$name.json\` |"$'\n'
    if [ "$secrets" -gt 0 ]; then
      locs=$(head -20 "$lines" | tr '\n' ';')
      file_card "estate-scan: $secrets secret finding(s) in $name" "Weekly scan ($mode_txt). Redacted detail under $detail_dir. First locations (rule file commit:line): $locs" "estate-scan-secrets-$name"
    fi
    if [ "$advn" -gt 0 ]; then
      adv_repos=$((adv_repos + 1)); adv_names="$adv_names $name($adv)"
    fi
  fi
  advn=0
done

# One card for the whole estate's advisories, not one for each repo: a first run
# finds a backlog in most repos with a lockfile, and a card for each buries the board.
if [ "$adv_repos" -gt 0 ]; then
  file_card "estate-scan: dependency advisories in $adv_repos repo(s)" "Weekly scan. Counts by repo:$adv_names. Detail under $detail_dir. An unpinned requirement is matched at its lowest allowed version, so those counts are an upper bound. A requirements file is read as written: packages it pulls in are not checked." "estate-scan-advisories"
fi

{
  echo "# Estate secret and advisory scan, $today"
  echo
  echo "Scope: $nrepos repos under the scan root; gitleaks history ($mode_txt, values redacted); osv-scanner on lockfiles (matched offline against downloaded advisory databases)."
  echo
  echo "| Repo | Secret findings | Advisories | Detail |"
  echo "|---|---|---|---|"
  printf '%s' "$rows"
  echo
  echo "Repos with ERROR did not complete and are not clean."
  echo "Advisory counts include development dependencies. An unpinned requirement is matched at its lowest allowed version, so that count is an upper bound. A requirements file is read as written: packages it pulls in are not checked."
} > "$report"
chmod 600 "$report"

echo "estate-scan: $nrepos repos, $errors errors, report $report"
[ "$errors" -gt 0 ] && exit 2
exit 0
