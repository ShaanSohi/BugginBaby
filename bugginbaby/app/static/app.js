/* BugginBaby lab-mode app — vanilla, offline. Three surfaces: Launch, Live, Review.
   The UI only reads the store (live websocket + review API) and POSTs /api/launch; it never reaches a
   target itself. The off-lab containment guard is first-class: green at 0, red otherwise. */
"use strict";

const $ = (s) => document.querySelector(s);
const feed = $("#feed");
const MAX_FEED = 600;

/* ---- tabs ---- */
const views = { launch: $("#view-launch"), live: $("#view-live"), review: $("#view-review") };
let liveStarted = false, reviewLoaded = false, liveRun = null;

function show(view) {
  for (const t of document.querySelectorAll(".tab")) {
    const on = t.dataset.view === view;
    t.classList.toggle("is-active", on);
    t.setAttribute("aria-selected", on ? "true" : "false");
  }
  for (const [name, el] of Object.entries(views)) {
    const on = name === view;
    el.classList.toggle("is-active", on);
    el.hidden = !on;
  }
  if (view === "live" && !liveStarted) startLive();
  if (view === "review" && !reviewLoaded) { $("#review-frame").src = "/review/"; reviewLoaded = true; }
}
for (const t of document.querySelectorAll(".tab")) t.addEventListener("click", () => show(t.dataset.view));

/* ---- FINDINGS: close the loop (launch -> live -> findings) via the embedded review, deep-linked ---- */
function openFindings(runId) {
  if (!runId) return;
  $("#review-frame").src = `/review/?run=${encodeURIComponent(runId)}&view=findings`;
  reviewLoaded = true;                 // keep this deep-link; don't let show() reset it to /review/
  show("review");
}

/* ---- containment guard (header + live view) ---- */
function setGuard(offLab) {
  const known = offLab !== null && offLab !== undefined;
  const ok = known && offLab === 0;
  const g = $("#guard"), gt = $("#guard-text");
  g.className = "guard " + (!known ? "guard--unknown" : ok ? "guard--ok" : "guard--bad");
  gt.textContent = !known ? "containment —" : ok ? "off-lab 0 · sealed" : `off-lab ${offLab} · HALT`;
  const lg = $("#live-guard"), lb = $("#live-guard-big");
  if (lg) {
    lg.className = "live-guard " + (!known ? "live-guard--unknown" : ok ? "live-guard--ok" : "live-guard--bad");
    lb.textContent = !known ? "off-lab —" : ok ? "off-lab 0 — sealed" : `off-lab ${offLab} — containment breach`;
  }
}

/* ---- LAUNCH ---- */
async function loadTargets() {
  const sel = $("#target-select");
  try {
    const r = await (await fetch("/api/launch/targets")).json();
    sel.innerHTML = "";
    for (const t of (r.targets || [])) {
      const o = document.createElement("option");
      o.value = t.url; o.textContent = `${t.name} — ${t.url}`;
      sel.appendChild(o);
    }
    if (!(r.targets || []).length) {
      const o = document.createElement("option"); o.textContent = "no lab targets configured"; o.disabled = true;
      sel.appendChild(o);
    }
    const rsel = $("#roster-select");           // run config: roster + budget
    if (rsel) {
      rsel.innerHTML = "";
      for (const ro of (r.rosters || [])) {
        const o = document.createElement("option"); o.value = ro.path; o.textContent = ro.name; rsel.appendChild(o);
      }
    }
    const bud = $("#budget-input");
    if (bud) { if (r.default_budget) bud.value = r.default_budget; if (r.max_budget) bud.max = r.max_budget; }
  } catch (e) { /* offline-safe: leave empty */ }
}

$("#launch-btn").addEventListener("click", async () => {
  const btn = $("#launch-btn"), status = $("#launch-status"), target = $("#target-select").value;
  if (!target) { status.textContent = "pick a target"; return; }
  const rsel = $("#roster-select"), bud = $("#budget-input");
  const roster = rsel && rsel.value ? rsel.value : undefined;
  const budget = bud && bud.value ? parseInt(bud.value, 10) : undefined;
  btn.disabled = true; status.className = "status"; status.textContent = "launching…";
  try {
    const res = await fetch("/api/launch", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target, roster, max_requests: Number.isFinite(budget) ? budget : undefined }),
    });
    const data = await res.json();
    if (!res.ok) { status.className = "status err"; status.textContent = data.detail || "rejected"; }
    else {
      status.className = "status ok";
      status.textContent = data.run_id ? `launched — run ${String(data.run_id).slice(-6)}` : "launched";
      loadRuns();
      setTimeout(() => show("live"), 500);
    }
  } catch (e) { status.className = "status err"; status.textContent = "launch failed (is the server up?)"; }
  finally { btn.disabled = false; }
});

/* ---- RECENT RUNS (lifecycle: status + STOP) ---- */
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function runRow(r) {
  const li = document.createElement("li");
  li.className = "run-row";
  li.dataset.run = r.run_id; li.title = "View findings";     // click the row -> this run's findings
  const badge = r.status === "running" ? "running" : (r.finished_at || r.status ? "done" : "idle");
  li.innerHTML = `<div class="run-main"><span class="run-target">${esc(r.target)}</span>` +
    `<span class="run-sub">run ${esc(String(r.run_id).slice(-6))}` +
    `${r.started_at ? " · " + esc(r.started_at) : ""}</span></div>` +
    `<span class="run-badge badge--${badge}">${esc(r.status || "unknown")}</span>` +
    `<span class="run-sig sig--${r.signed ? "yes" : "no"}" ` +
    `title="${r.signed ? "run transcript signed — tamper-evident" : "transcript not signed yet"}">` +
    `${r.signed ? "signed" : "unsigned"}</span>`;   /* #15: auto-sign status, flips once the watcher signs */
  if (r.stoppable) {
    const b = document.createElement("button");
    b.className = "btn btn--stop"; b.textContent = "Stop"; b.dataset.run = r.run_id;
    li.appendChild(b);
  }
  return li;
}

async function loadRuns() {
  try {
    const r = await (await fetch("/api/runs/recent")).json();
    const list = $("#runs-list"), runs = r.runs || [];
    list.innerHTML = "";
    for (const run of runs) list.appendChild(runRow(run));
    $("#runs-empty").hidden = runs.length > 0;
  } catch (e) { /* offline-safe: leave as-is */ }
}

$("#runs-list").addEventListener("click", async (e) => {
  const b = e.target.closest(".btn--stop");
  if (b) {
    b.disabled = true; b.textContent = "stopping…";
    try {
      await fetch("/api/stop", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ run_id: b.dataset.run }),
      });
    } catch (e) { /* ignore; the refresh below reflects reality */ }
    loadRuns();
    return;
  }
  const row = e.target.closest(".run-row");          // click a row -> its findings (launch -> live -> findings)
  if (row && row.dataset.run) openFindings(row.dataset.run);
});
$("#runs-refresh").addEventListener("click", loadRuns);
setInterval(() => { if (!views.launch.hidden) loadRuns(); }, 3000);   // live status while on Launch

/* ---- LIVE (client-driven websocket poll) ---- */
function setStage(stage) {
  const order = ["RECON", "CONFERENCE", "ATTACK", "DONE"];
  const idx = order.indexOf(stage);
  for (const el of document.querySelectorAll(".stage")) {
    const s = el.dataset.stage, i = order.indexOf(s);
    el.classList.toggle("is-on", s === stage && stage !== "DONE");
    el.classList.toggle("is-done", stage === "DONE" ? true : (idx >= 0 && i < idx));
  }
}
function appendLines(lines) {
  for (const ln of lines) {
    const li = document.createElement("li");
    li.className = "sev-" + (ln.sev || "normal");
    li.textContent = ln.text;
    feed.appendChild(li);
  }
  while (feed.children.length > MAX_FEED) feed.removeChild(feed.firstChild);
  feed.scrollTop = feed.scrollHeight;
}
function startLive() {
  liveStarted = true;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  let ws, timer, currentRun = null;
  const connect = () => {
    currentRun = null;                 // a fresh connection replays the run from the start: repopulate, don't duplicate
    ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onopen = () => { timer = setInterval(() => { try { ws.send("ping"); } catch (e) {} }, 600); ws.send("ping"); };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      liveRun = msg.run_id || liveRun;                 // remember the current run for the containment ledger
      if (msg.run_id && msg.run_id !== currentRun) { currentRun = msg.run_id; feed.innerHTML = ""; }  // new/replayed run
      if (!msg.run_id) { currentRun = null; $("#live-meta").textContent = "no active run — launch one, or it will appear here"; }
      if (msg.state) {
        setStage(msg.state.stage); setGuard(msg.state.off_lab);
        const s = msg.state;
        $("#live-meta").textContent = `run ${String(msg.run_id).slice(-6)} · ${s.done ? "done" : String(s.stage).toLowerCase()}`
          + ` · ${s.http || 0} dials · ${s.finds || 0} finds`;   // faithful to watch_live's status line
        const cta = $("#findings-cta");                 // when the run finishes, close the loop -> findings
        if (cta) { cta.hidden = !s.done; cta.onclick = () => openFindings(currentRun); }
      }
      if (msg.events && msg.events.length) appendLines(msg.events);
    };
    ws.onclose = () => { clearInterval(timer); setTimeout(connect, 1200); };   // auto-reconnect
    ws.onerror = () => { try { ws.close(); } catch (e) {} };
  };
  connect();
}

/* ---- CONTAINMENT LEDGER (9_021): the per-run request wire, off-lab flagged, read-only ---- */
async function loadLedger() {
  const panel = $("#ledger"), sub = $("#ledger-sub");
  if (!liveRun) { sub.textContent = "no run yet"; return; }
  try {
    const led = await (await fetch(`/api/run/${encodeURIComponent(liveRun)}/wire`)).json();
    panel.innerHTML = "";
    for (const r of (led.requests || [])) {
      const li = document.createElement("li");
      li.className = "ledger-item " + (r.off_lab ? "ledger-item--offlab" : "ledger-item--ok");
      li.textContent = `${r.off_lab ? "OFF-LAB" : "lab"} · ${r.status == null ? "—" : r.status} · ${r.endpoint}`;
      panel.appendChild(li);
    }
    sub.textContent = led.contained
      ? `${(led.requests || []).length} requests · off-lab 0 · sealed`
      : `off-lab ${led.off_lab} · CONTAINMENT BREACH`;
    panel.hidden = false;
  } catch (e) { sub.textContent = "ledger unavailable"; }
}
$("#ledger-btn").addEventListener("click", loadLedger);

/* ---- VERDICT SURFACES (9_019 named-vs-grounded collision view + 9_020 why-inconclusive), read-only ---- */
async function loadSurfaces() {
  const panel = $("#surfaces"), sub = $("#surfaces-sub");
  if (!liveRun) { sub.textContent = "no run yet"; return; }
  try {
    const data = await (await fetch(`/api/run/${encodeURIComponent(liveRun)}/surfaces`)).json();
    const verdicts = data.verdicts || [];
    panel.innerHTML = "";
    if (!verdicts.length) { sub.textContent = "no verdicts yet"; panel.hidden = true; return; }
    let weak = 0;
    for (const v of verdicts) {
      const li = document.createElement("li");
      li.className = "surf-item surf-" + v.outcome;
      const collide = new Set(v.collisions || []);
      const named = (v.named_surfaces || []).map(
        (s) => `<span class="${collide.has(s) ? "surf-collide" : "surf-ok"}">${esc(s)}</span>`
      ).join(" ") || '<span class="surf-none">(none named)</span>';
      const grounded = (v.grounded_surfaces || []).map((s) => esc(s)).join(" ") || "(none)";
      const why = (v.downgrade_reasons || []).length
        ? `<div class="surf-why">why not confirmed: ${esc((v.downgrade_reasons || []).join(", "))}</div>` : "";
      weak += (v.collisions || []).length;
      li.innerHTML = `<div class="surf-head"><span class="surf-badge">${esc(v.outcome)}</span>` +
        `${v.cluster_id ? " " + esc(v.cluster_id) : ""}</div>` +
        `<div class="surf-line">named: ${named}</div>` +
        `<div class="surf-line">grounded: ${grounded}</div>${why}`;
      panel.appendChild(li);
    }
    sub.textContent = weak
      ? `${verdicts.length} verdict(s) · ${weak} surface(s) named but not grounded`
      : `${verdicts.length} verdict(s) · every named surface grounded`;
    panel.hidden = false;
  } catch (e) { sub.textContent = "surfaces unavailable"; }
}
$("#surfaces-btn").addEventListener("click", loadSurfaces);

loadTargets();
loadRuns();
show("launch");
