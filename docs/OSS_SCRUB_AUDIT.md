# OSS pre-publish scrub audit — 2026-12-23

Read-only audit of the **tracked** tree (what would ship if this repo is made public). **Nothing was
deleted, hidden, or changed by this audit** — every item below is a finding or a decision for Gurshaan.
Scope: 122 tracked files on `main` (`0119033`).

> **UPDATE (2026-12-23, post-decision):** the decisions below have since been made and executed — license
> **GPL-3.0**; **publish all internal docs**, foldered under [`devlog/`](../devlog/); identity kept as
> "Gurshaan Sohi" with the **email scrubbed from git history**. So the "untracked → won't ship" rows below
> (CHAT_REFERENCE, the reports, `Firehoses/`, `Creative Ideas/`) now **do** ship, under `devlog/`, with the
> local identifiers scrubbed. This section is kept as the pre-decision record.

## 1. Secrets / credentials — CLEAN
- **No real `.env` is tracked** — only `.env.example`. Good.
- **No API keys, tokens, private keys, or hard-coded passwords** found in tracked files (scanned for
  `api_key`/`secret_key`/`-----BEGIN`/`ghp_`/`xox*`/`AKIA*`/`bearer …`/`password=`). The one pattern hit was a
  Juice-Shop **endpoint name** (`/encryptionkeys`) in CHAT_REFERENCE.md — a target surface, not a credential.
- No ignored artifact is tracked: `data/`, `*.db`, `.venv/`, `__pycache__/`, `.review-demo/`, `dist/`,
  `build/` are all absent from the tree. (The run store `data/bugginbaby.db`, which contains Juice-Shop
  response snippets, is correctly untracked.)

## 2. External hosts / IPs / PII
- **No non-lab IPs.** Every IPv4 in the tree is the lab subnet `172.30.0.0/24` / target `172.30.0.10`,
  loopback `127.0.0.1`, or the bind sentinel `0.0.0.0` — all expected and documented (README lab table).
- **Local-environment identifiers appear in `CHAT_REFERENCE.md`** (lines ~560, 903, 924, 938): the OS
  **username**, the **home-directory path**, the **device name**, and a session scratchpad temp path. These
  are harmless on a private repo but are personal-infrastructure details on a public one. *(Not reproduced
  here — this audit ships too. See those lines.)* **→ a curate/scrub decision for CHAT_REFERENCE.md below.**
- **Git history** carries the author's real name + email on every commit (inherent to git). It cannot be
  removed without rewriting history. **→ decision below.**
- No `claude.ai` session URLs are in tracked files.

## 3. Internal process docs — TRACKED (ship) vs UNTRACKED (won't ship)
These are development narrative/logs, not product docs. **Decision for each tracked one: keep-public /
make-private (untrack, keep local) / curate (edit down before publishing).** This audit acts on none of them.

| Doc | Tracked? | Ships? | Note / recommendation (Gurshaan decides) |
|---|---|---|---|
| `CHAT_REFERENCE.md` (~2.4k lines) | **TRACKED** | **yes** | The full build narrative + rationale. Rich, but contains the local identifiers (§2) and a lot of internal process detail. **Recommend: curate or make-private before a public release**, or keep public if you're comfortable (it's a genuinely good design-rationale record — just scrub §2). |
| `docs/AUDIT_BACKLOG.md` | **TRACKED** | **yes** | Internal findings/triage log (bright-line items, FP forensics). Useful transparency for a security tool, but exposes the roadmap of known gaps. **Recommend: keep-public (it shows rigor) or curate.** |
| `NIGHT_LOG_2026-11-16_conf-rework.md` | **TRACKED** | **yes** | One dated dev log at the repo root. **Recommend: move under `docs/` or make-private** (a stray top-level log reads oddly in a public repo). |
| `MORNING_REPORT_*.md` (several) | untracked | no | Won't ship. Decide if any should be published as release notes. |
| `NIGHT_LOG_2026-11-14*.md`, other reports | untracked | no | Won't ship. |
| `Firehoses/` (FH1–FH8 idea archive) | untracked | no | Won't ship. |
| `Creative Ideas/` (tiered backlog) | untracked | no | Won't ship. |
| `watch_live.py`, `watch_run.py` (dev monitors) | untracked | no | **Source** that won't ship; decide if they should be tracked (the app folds `watch_live`'s logic into `bugginbaby/app/live.py` on the held `app-lab-mode` branch). |

## 4. `.gitignore` coverage
Current: `.venv/`, `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `data/`, `.superpowers/`,
`.claude/settings.local.json`. **Covers the essentials; nothing ignorable is currently tracked.**
**Gaps to add (Phase 2 tightens these):** `.review-demo/`, `dist/`, `build/`, `*.egg-info/`, `.mypy_cache/`,
`*.db` (belt-and-suspenders beyond `data/`), `graphify-out/` (raw graph-tool output; the curated artifact
goes under `docs/ARCHITECTURE/`), and the stray-untracked `talk/`, `.agents/`, `desktop.ini`, `skills-lock.json`
so an `git add -A` can't sweep them in.

## 5. DECISIONS NEEDED FROM GURSHAAN
1. **License** — not chosen (your call). A `LICENSE` **placeholder** with a TODO was created in Phase 2
   noting MIT / Apache-2.0 / GPL-3.0; **pick one** (Apache-2.0 is common for security tooling for its patent
   grant; MIT for maximum permissiveness; GPL-3.0 for copyleft — your choice, not mine).
2. **CHAT_REFERENCE.md** — scrub the local identifiers (§2) and decide keep-public / curate / make-private.
3. **`docs/AUDIT_BACKLOG.md` and `NIGHT_LOG_2026-11-16_conf-rework.md`** — keep-public / curate / relocate.
4. **Git history** — the author name+email (and the local paths inside CHAT_REFERENCE's history) ship with
   history. If that matters for a public repo, decide whether to rewrite history (e.g. a squashed public
   branch) or accept it. *(Out of scope for a docs pass — flagging only.)*
5. **Ongoing leak protection** — consider an automated pre-commit leak guard (e.g. the `privacy-guard` skill /
   `gitleaks`) before going public. **Not installed here** (this was a read-only audit); your call to add it.

*Nothing in this audit was acted on. The scaffolding in Phase 2 (README/RESPONSIBLE_USE/SECURITY/CONTRIBUTING/
templates/LICENSE-placeholder/.gitignore) is additive and reversible.*
