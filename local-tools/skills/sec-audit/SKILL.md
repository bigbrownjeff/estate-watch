---
name: sec-audit
description: Security review of code on this estate - a diff before a pull request, or a full audit of one repository. Use when asked to "security audit", "security review", "find vulnerabilities", or before opening a pull request that touches auth, input handling, a Worker, or anything that reaches the internet. Runs Cloudflare's security-audit skill through the estate wrapper, which pins the reviewers' model and caps their turns and spend.
---

# Security audit (estate door)

Cloudflare's `security-audit-skill` is vendored at a pinned commit under `~/.claude/vendor/security-audit-skill/`. Do not load or follow its `SKILL.md` directly: it tells the driver to run every reviewer on the session's model. Run `~/.claude/bin/sec-audit` instead. It starts reviewers on Sonnet or Opus only, read-only, with a turn cap and a spend cap, and it writes under `~/.claude/security-audit/`, never inside a repository.

## Before a pull request: diff review (1 agent, about 20 seconds)

```bash
~/.claude/bin/sec-audit diff --repo <worktree>
```

- Exit 0: no finding blocks. Read `review-comment.md` anyway; a medium finding does not block and is often real.
- Exit 1: a high finding blocks. Fix it or show why it is wrong, then run again.
- Exit 2: the review did not run. This is never a pass.
- Fix a real finding in the same branch. Do not paste the review into a pull request on a public repository.

## A full audit of one repository

1. `~/.claude/bin/sec-audit plan --repo <checkout> [--scope <path>]...` prints the agent count and starts nothing.
2. Tell the user the count, the models (Sonnet reviewers, Opus checkers) and that the report is private. More than 10 agents needs the user's yes; then pass `--agents-ok <count>`.
3. `~/.claude/bin/sec-audit run --repo <checkout> [--scope <path>]... [--agents-ok <count>]`.
4. Read `FINAL-REPORT.md`. Every finding is a claim from reading source, checked once by a second model. Confirm a finding against the code before you act on it or repeat it. The owner persona of the repository decides what to fix.

## What the owner persona supplies

A `THREAT-MODEL.md` at the repository root makes both reviews more accurate: who can attack, what must hold, what is wanted and not wanted. Only the owner knows the deployment facts (which hostnames sit behind Cloudflare Access, what is public, which data is sensitive). Ask the vendored skill's `THREAT-MODEL.md` for the format. The file is as public as its repository: no secrets, no open defects, no client names.

## Limits

- No code is run. Findings are leads.
- `run` exits 3 when the report names a gap. The usual gap: the cross-unit pass added a finding, and this command does not run a second check on those. Treat such a finding as an unchecked lead and read the code.
- Dependency advisories are not this tool's job here: the weekly `estate-scan.sh` does them offline.
- The skill's dependency step is never used: it sends package names out and can download third-party archives.
- To move to a newer upstream commit: vet the new tree first, vendor it beside the old one, then change the pin in `sec-audit`.
