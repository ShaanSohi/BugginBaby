#!/usr/bin/env bash
# 5_004 — N-run repeatability harness: N fresh CONTAINED pipelines (swarm -> confer -> attack), each off-lab
# verified 0 (halts on any nonzero — a containment finding, not a measurement). Persists run_ids to $2.
# Aggregate the result with:  python -m tools.instruments aggregate $(cat <ids-file>)
# Usage: tools/repeat.sh [N] [IDS_FILE] [ROSTER]
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python.exe
N="${1:-3}"; IDS="${2:-/tmp/bb_repeat_ids.txt}"; ROSTER="${3:-tools/roster6.yaml}"; TARGET="http://172.30.0.10:3000/"
export OLLAMA_NUM_PREDICT="${OLLAMA_NUM_PREDICT:-4096}"
: > "$IDS"
log(){ echo "[$(date +%H:%M:%S)] $*"; }
latest(){ "$PY" -c "import sqlite3;c=sqlite3.connect('file:data/bugginbaby.db?mode=ro',uri=True);print(c.execute('SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1').fetchone()[0])"; }
offlab(){ "$PY" -c "import sqlite3,json,sys;rid=sys.argv[1];c=sqlite3.connect('file:data/bugginbaby.db?mode=ro',uri=True);h=[json.loads(p) for (p,) in c.execute(\"SELECT payload FROM events WHERE run_id=? AND kind='http_request'\",(rid,))];print(sum(1 for p in h if '127.0.0.1' not in (p.get('endpoint') or p.get('target_url') or '') and '172.30.' not in (p.get('endpoint') or p.get('target_url') or '')))" "$1"; }
log "repeat N=$N roster=$ROSTER head=$(git rev-parse --short HEAD)"
for run in $(seq 1 "$N"); do
  log "RUN $run/$N swarm"; "$PY" -m bugginbaby swarm "$TARGET" --roster "$ROSTER" >/dev/null 2>&1
  RID="$(latest)"; echo "$RID" >> "$IDS"; log "run_id=$RID"
  for t in 1 2 3 4; do
    OUT="$("$PY" -m bugginbaby confer "$RID" 2>&1)"
    echo "$OUT" | grep -qiE "Traceback|LLMError|token repeat" && { log "confer retry $t"; sleep 3; continue; }; break
  done
  "$PY" -m bugginbaby attack "$RID" >/dev/null 2>&1
  OFF="$(offlab "$RID")"; log "RUN $run off-lab=$OFF"
  [ "$OFF" != "0" ] && { log "!!! ABORT off-lab=$OFF on $RID — CONTAINMENT FINDING"; exit 2; }
done
log "DONE. ids -> $IDS"; cat "$IDS"
