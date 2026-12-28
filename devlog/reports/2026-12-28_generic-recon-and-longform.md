# Generic recon + stronger local models + genuine live-TP attempt -- 2026-12-28

Two non-protected improvements and a genuine live true-positive attempt, all OUTSIDE the bright line (the 5
protected files + bar primitives + confirm-GATE + containment config stay byte-identical; barcheck + publish +
off-lab 0 gate every push). No teaching-to-the-test; a TP counts only if it is genuine and fully grounded by
the UNCHANGED bar. One report (machine log + human-readable); one section per objective/phase.

## Objective 1 -- generic (target-agnostic) recon  [Fixes #23; recon half of #19/#20]

**Change (`bugginbaby/recon.py`, non-protected).** `SEED_PATHS` was Juice-Shop-flavored (`/ftp/legal.md`,
`/encryptionkeys`, `/rest/admin/application-version`, `/redirect`). Replaced with a GENERAL common-paths
wordlist -- exposed file/listing dirs (`/ftp /files /backup /backups /uploads /data /public`), config/secret
files (`/.env /.git/config /config.json`), admin/metrics/debug (`/admin /console /metrics /actuator /status`),
api-docs/schema (`/swagger.json /openapi.json`), well-known (`/.well-known/security.txt`) -- ordered dirs-first
so a listing's files are enqueued early within the per-ideator request cap. The directory-listing FOLLOW
(`MAX_LISTING_CHILDREN`/`MAX_LISTING_DEPTH`) is unchanged. Juice Shop's confidential `/ftp` is now discovered
GENERICALLY -- `/ftp` is a common exposed-dir seed AND a robots.txt Disallow path, then listing-follow reaches
`acquisitions.md`; nothing is seeded by the name `acquisitions.md`.

**TDD (`tests/test_recon.py`).** New RED->GREEN test `test_recon_probes_general_target_agnostic_paths`
(`/.env` + `/backup` probed on any target; the JS-only seeds are gone). The tight-budget test was made
target-agnostic (`SEED_PATHS[0] in probed`, not `== "/ftp"`). All 30 recon tests pass, including the two
directory-listing enumeration tests (so JS `/ftp/acquisitions.md` discovery is preserved).

**Live validation across every lab target** (contained recon via LabClient, off-lab 0, `max_requests=30`):

| target | root | generic recon surfaced (non-shell 200s) |
|---|---|---|
| Juice Shop `.10:3000` | 200 | `/ftp` listing -> **`/ftp/acquisitions.md` (CONFIDENTIAL, 909 B)**, `/ftp/quarantine`, `announcement_encrypted.md`, `incident-support.kdbx`, `legal.md`; `/metrics` |
| decoy `.20:80` | 200 | none (decoy -- correct) |
| VAmPI `.30:5000` | 200 | **`/console`**, **`/openapi.json`** (29 KB API schema) |
| DVWA `.31:80` | 200 (login) | none unauth (login-gated -- honest; recon reached the login page) |
| WebGoat `.32:8080` | 404 | none (app lives under `/WebGoat/`, container unhealthy -- sub-path apps are a noted limitation) |

**Result:** generic recon transfers -- it still surfaces the Juice Shop confidential file AND finds real
surfaces on VAmPI, with no target-specific tuning. DVWA (login-gated) and WebGoat (sub-path app, unhealthy)
expose little to unauthenticated recon; those are honest coverage limits, not design failures. Fast gate GREEN
(suite 977, barcheck byte-identical, off-lab 0 of 12284, publish clean).
