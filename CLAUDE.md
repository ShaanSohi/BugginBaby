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
