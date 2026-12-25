# BugginBaby — working notes for Claude Code

Design lives in `DESIGN.md` (build spec) and `devlog/reference/CHAT_REFERENCE.md` (narrative — the user's; do **not** write to it).
This file holds standing rules for autonomous / long sessions.

**Standard skills** to use where they apply: superpowers (planning + TDD), graphify (architecture/flow graphs),
ponytail (smallest complete change), apple-design (UI look & feel). Load each via the Skill tool when the work fits it.

## Autonomous-run rules (standing)

1. **Resumability — commit-or-log every unit before the next begins.** A kill or usage-limit reset must lose at most one
   unit of work. Commit per logical change and keep an append-only run log, so a pause never loses progress. [FH3 §263]

2. **Pre-flight assumptions are CHECKED, not trusted.** Any destructive step (a `git restore`/`reset`, a delete, an
   overwrite) carries its own verification gate run *before* the step; a failed gate is **STOP-and-log**, not proceed.
   (The night-shift "CRLF-noise" files were really uncommitted work — the mandated `git diff --ignore-cr-at-eol` check
   caught it before a blind `restore` could discard them.) [FH3 §264]

3. **Conform to a red safeguard; never widen it.** When a safeguard test goes red, fix the *code* to satisfy the guard
   (e.g. drop a disallowed import), never loosen the guard (do not add to the allowlist). Editing a safeguard — the
   governor, the LabClient allowlist/caps, `clamp_likelihood`/`_BANDS`/floors, `adjudicate`, `_enforce_verdict`, the
   review read-only/loopback guarantees, or the chokepoint AST walk — **needs human review**. (The trainer's `import math`
   tripped the default-deny import allowlist; the fix was `** 0.5`, not widening the list.) [FH3 §265]

4. **Mark a worked issue ACTIVE when you start it.** Before working any OPEN GitHub issue (any bugfix), first make it
   visibly active: ensure the `active` label exists (`gh label create active --color FBCA04 --description "being worked
   on" || true`), then `gh issue edit <n> --add-label active` + a one-line comment `work started on <branch>`. On
   landing, the commit/merge `Fixes #n` closes it; then remove the `active` label. On a held or aborted fix, LEAVE it
   `active`+open (it reflects held WIP). This keeps the public tracker honest about what is in flight.

5. **Open a GitHub issue for every bug, held item, and known gap — not just a report note.** For every real bug found,
   every piece of work HELD or left incomplete, and every known gap / limitation / deferred decision worth tracking,
   open a GitHub issue with a clear title + label, IDENTIFIER-CLEAN (no device/user/host names; the publish-gate
   identifier rules apply to issue titles/bodies too). Fix non-bright-line bugs and close via `Fixes #n`; leave
   bright-line / needs-review items OPEN for a maintainer together-session. Mark an issue active when you start it
   (rule 4). The report summarizes; the tracker is the source of truth for what is open. (Companion to rule 4.)
