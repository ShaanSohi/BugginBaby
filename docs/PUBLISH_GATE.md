# Pre-publish gate (fail-closed)

Before this repository is pushed to a public remote for the first time, **every** check below must pass. It is
**fail-closed**: if any check fails, **do not push** — halt and fix. This file is the canonical template; a
publish report records each check's outcome against it.

> **Why (f) exists.** An earlier attempt scrubbed local identifiers from the working **tree** and rewrote the
> author/committer **email metadata**, but never checked history **content** — the pre-scrub commits still
> carried the identifier strings in their blobs. A tree-only check (c) would have let that leak through on push.
> Check (f) closes that gap: it scans **all reachable history**, not just the current tree.

## The checks

- **(a) Tests green.** The full unit suite passes on `main`
  (`pytest -m "not live and not llm"`).
- **(b) Email metadata + content clean.** `git log --all --format='%ae %ce'` shows **only** the publishing
  noreply address, and the old personal email appears **nowhere** in history or the tree.
- **(c) No identifiers in the tree.** Zero occurrences of the local username, device name, or home/scratch
  paths in the tracked working tree.
- **(d) Secrets + ignores.** Only `.env.example` is tracked (no real `.env`, no keys/tokens/private keys); and
  `.gitignore` covers `data/`, `*.db`, virtualenvs, `__pycache__`, `graphify-out/`, and build artifacts
  (`dist/`, `build/`).
- **(e) Auth.** `gh auth status` is logged in as the intended publishing account. *(The GitHub CLI login is
  interactive and owner-performed; the token never leaves the owner's machine.)*
- **(f) No identifiers across ALL history.** Zero occurrences of the local username, device name, home/scratch
  paths, or old email across **every reachable commit's blobs and messages** — not only the current tree.

## How to run (f) and (c) without writing identifiers down

Derive the identifier strings from the environment and history at run time (never commit them to a file):

```bash
# search every reachable commit's content + the tree for a derived pattern; expect 0
git grep -F -I -i -c -e "<derived-pattern>" $(git rev-list --all)
git grep -F -I -i -c -e "<derived-pattern>"            # the tree
```

The scrub itself uses `git filter-repo --replace-text <rules>` with a rules file built **outside** the repo
(and never committed), mapping each identifier to a neutral placeholder and the old email to the noreply.

## Fail-closed rule

`(a) AND (b) AND (c) AND (d) AND (e) AND (f)` — all true, or **no push**. The four held development branches
are never pushed; only `main` is published.
