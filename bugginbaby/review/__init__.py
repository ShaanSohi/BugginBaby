"""The Review UI (DESIGN §10) — the explainability instrument.

Read-only, after-action review of a completed run: it reads the persisted store (events +
reports) and shapes it for display/replay. It NEVER triggers a run, attacks, or mutates run
data. The FastAPI server that serves this to a loopback browser is a held item (see
NIGHT_REPORT.md): importing fastapi would trip the only-labclient-touches-the-network
structural test, so this package stays server-free — data.py (sqlite3) + views.py (pure).
"""
