"use strict";
// Review UI — reads the shaped run bundle (tonight a fixture; the held server will serve the same shapes)
// and renders an after-action review: run browser, replay transport, findings, transcript, attacks, analysis.

const $ = (s, r = document) => r.querySelector(s);
const el = (tag, cls, html) => { const n = document.createElement(tag); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };
const esc = (s) => String(s == null ? "" : s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const ms = (v) => v == null ? "—" : v >= 1000 ? (v / 1000).toFixed(v >= 10000 ? 0 : 1) + "s" : Math.round(v) + "ms";
const statusClass = (s) => s == null ? "" : "s" + String(s)[0];
const when = (iso) => { if (!iso) return "—"; try { return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); } catch { return iso; } };

let DATA = null;       // the index: {targets, runs, bundles}
let B = null;          // the active run's bundle: {overview, replay, findings, transcript, attacks, analysis}
let CUR_RUN = null, STEPS = [], IDX = 0, PLAYING = null;

// Data source — the loopback review server. These two bodies are the only seam between the fixture
// and the live store; the rest of this file is unchanged whichever is behind them.
async function loadIndex() {
  const targets = (await (await fetch("/api/targets")).json()).targets || [];
  const runs = [];
  for (const t of targets) {
    const rs = (await (await fetch("/api/runs?target=" + encodeURIComponent(t.target))).json()).runs || [];
    runs.push(...rs);
  }
  return { targets, runs };
}
async function loadRun(id) { return (await (await fetch("/api/run/" + encodeURIComponent(id))).json()); }

async function boot() {
  try {
    DATA = await loadIndex();
  } catch (e) {
    $(".stage").innerHTML = `<div class="empty">No run data to review yet. Run a pentest, then reopen this page.</div>`;
    return;
  }
  if (!DATA.runs || !DATA.runs.length) { $(".stage").innerHTML = `<div class="empty">No runs recorded yet.</div>`; return; }
  renderRail(); wireTabs(); wireKeys();
  const q = new URLSearchParams(location.search);          // deep-link a run / view / replay step
  const want = q.get("run");
  const first = DATA.runs.find((r) => r.run_id === want) || DATA.runs[0];
  await selectRun(first.run_id);
  if (q.get("step") != null) go(parseInt(q.get("step"), 10) || 0);
  const view = q.get("view");
  show(["replay", "findings", "transcript", "attacks", "analysis"].includes(view) ? view : "replay");
}

async function selectRun(id) {
  CUR_RUN = id;
  B = await loadRun(id);
  STEPS = (B.replay && B.replay.steps) || [];
  renderRunbar(); renderReplay(); renderFindings(); renderTranscript(); renderAttacks(); renderAnalysis();
  [...$("#rail-runs").querySelectorAll(".run")].forEach((n) => n.classList.toggle("on", n.dataset.run === id));
}

/* ---- run browser ---- */
function renderRail() {
  const wrap = $("#rail-runs"); wrap.innerHTML = "";
  const byTarget = new Map();
  DATA.runs.forEach((r) => { if (!byTarget.has(r.target)) byTarget.set(r.target, []); byTarget.get(r.target).push(r); });
  for (const [target, runs] of byTarget) {
    const head = el("div", "tgt");
    head.innerHTML = `<span class="host">${esc(hostOf(target))}</span><span class="n">${runs.length} run${runs.length === 1 ? "" : "s"}</span>`;
    wrap.appendChild(head);
    runs.forEach((r) => {
      const b = el("button", "run"); b.dataset.run = r.run_id;
      b.innerHTML = `<span class="id">${esc(r.run_id)}</span>
        <span class="meta"><span class="dot ${esc(r.status || "running")}"></span>${esc(r.status || "running")} · ${when(r.started_at)}</span>`;
      b.onclick = () => selectRun(r.run_id);
      wrap.appendChild(b);
    });
  }
}

function renderRunbar() {
  const o = B.overview || {};
  const v = o.verdicts || {};
  $("#runbar").innerHTML = `
    <div><div class="t-host">${esc(hostOf(o.target))}</div>
      <div class="t-sub">${esc(o.run_id || "")} · ${when(o.started_at)} → ${when(o.finished_at)} · ${esc(o.status || "")}
        · ${(o.counts || {}).findings || 0} findings, ${(o.counts || {}).clusters || 0} clusters, ${(o.counts || {}).attacks || 0} attacks</div></div>
    <div class="verdicts">
      ${vchip("confirmed", v.confirmed)}${vchip("refuted", v.refuted)}${vchip("inconclusive", v.inconclusive)}
    </div>`;
}
const vchip = (k, n) => `<span class="vchip ${k}"><span class="dot"></span><b>${n || 0}</b> ${k}</span>`;

/* ---- replay (centerpiece) ---- */
function renderReplay() {
  const track = $("#track");
  [...track.querySelectorAll(".band,.tick")].forEach((n) => n.remove());
  const phases = B.replay.phases || ["recon", "conference", "attack"];
  const counts = {}; STEPS.forEach((s) => counts[s.phase] = (counts[s.phase] || 0) + 1);
  const total = STEPS.length || 1;
  phases.forEach((p) => {
    const band = el("div", "band " + p); band.style.width = ((counts[p] || 0) / total * 100) + "%";
    band.appendChild(el("span", "cap", p));
    track.appendChild(band);
  });
  const n = STEPS.length;
  STEPS.forEach((s, i) => {
    const t = el("div", "tick" + (["confirmed", "refuted", "inconclusive"].includes(s.kind) ? " " + s.kind
      : ["report_saved", "rebuttal_posted", "consensus_reached", "plan_developed", "attack_started"].includes(s.kind) ? " key" : ""));
    t.style.left = (n <= 1 ? 0 : (i / (n - 1)) * 100) + "%";
    track.appendChild(t);
  });
  $("#t-legend").innerHTML = ["recon", "conference", "attack"].map((p) =>
    `<i><span class="sw" style="background:var(--${p})"></span>${p}</i>`).join("");
  $("#t-start").onclick = () => go(0); $("#t-end").onclick = () => go(n - 1);
  $("#t-prev").onclick = () => go(IDX - 1); $("#t-next").onclick = () => go(IDX + 1);
  $("#t-play").onclick = togglePlay;
  track.onclick = (e) => { const r = track.getBoundingClientRect(); go(Math.round((e.clientX - r.left) / r.width * (n - 1))); };
  go(0);
}
function go(i) {
  IDX = Math.max(0, Math.min(STEPS.length - 1, i));
  const n = STEPS.length;
  $("#playhead").style.left = (n <= 1 ? 0 : (IDX / (n - 1)) * 100) + "%";
  $("#t-counter").textContent = `${IDX + 1} / ${n}`;
  renderFrame(STEPS[IDX]);
}
function togglePlay() {
  if (PLAYING) { clearInterval(PLAYING); PLAYING = null; $("#t-play").textContent = "▶"; return; }
  if (IDX >= STEPS.length - 1) IDX = -1;
  $("#t-play").textContent = "❚❚";
  PLAYING = setInterval(() => { if (IDX >= STEPS.length - 1) return togglePlay(); go(IDX + 1); }, 900);
}
function renderFrame(s) {
  if (!s) return;
  const f = $("#frame"); f.className = "frame " + s.phase;
  const reasoning = s.reasoning
    ? `<div class="reasoning">${esc(s.reasoning)}</div>`
    : `<div class="reasoning none">no reasoning recorded for this step</div>`;
  f.innerHTML = `
    <div class="fhead"><span class="pill ${s.phase}">${esc(s.phase)}</span>
      <span class="agent">${esc(s.agent)}</span></div>
    <h2>${esc(s.title)}</h2>
    ${s.summary ? `<div class="summary">${esc(s.summary)}</div>` : ""}
    ${reasoning}
    <div class="data">${frameData(s)}</div>`;
}
function frameData(s) {
  const d = s.data || {};
  if (s.kind === "report_saved") {
    return block("observed evidence", evList(d.evidence)) +
      kvBlock({ persona: d.persona, confidence: d.confidence, endpoints: (d.endpoints || []).join(", ") });
  }
  if (s.kind === "step_executed") return block("request", reqLine(d) + (d.snippet ? snippet(d.snippet) : ""));
  if (["confirmed", "refuted", "inconclusive"].includes(s.kind)) {
    const ev = (d.evidence || []).map(reqLine).join("");
    const t = d.telemetry || {};
    return (ev ? block("evidence (target-space)", ev) : "") +
      kvBlock({ outcome: s.kind, "impact grade": d.impact_grade || "—", requests: t.requests, "time to verdict": ms(t.time_to_verdict_ms) });
  }
  if (s.kind === "cluster_formed") return kvBlock({ cluster: d.cluster_id, members: (d.members || []).join(", "), personas: (d.personas || []).join(", ") });
  const keys = Object.keys(d).filter((k) => d[k] != null && typeof d[k] !== "object");
  return keys.length ? kvBlock(Object.fromEntries(keys.map((k) => [k, d[k]]))) : "";
}

/* ---- findings board ---- */
function renderFindings() {
  const rows = (B.findings && B.findings.clusters) || [];
  const v = $("#view-findings");
  if (!rows.length) { v.innerHTML = empty("No clusters were ranked for this run."); return; }
  v.innerHTML = `<h3 class="sec">Clusters ranked by likelihood × impact — the Conference's priority call, with the attack-pair's verdict.</h3>
    <div class="board">${rows.map(fcard).join("")}</div>`;
}
function fcard(c) {
  const pct = (x) => Math.round((x || 0) * 100);
  return `<div class="fcard"><div>
      <div class="vc">${esc(c.cluster_id)}</div>
      <div class="hyp">${esc(c.rebuttal_answer || "")}</div>
      <div class="badges">
        ${tag("sup-" + (c.support || "na"), "support: " + (c.support || "—"))}
        ${c.outcome ? tag("out-" + c.outcome, c.outcome + (c.impact_grade ? " · " + c.impact_grade : "")) : tag("", "not executed")}
        ${c.learning_value != null ? tag("learn", "learning value " + c.learning_value) : ""}
      </div>
      ${c.what_would_make_it_real ? `<div class="hyp" style="margin-top:10px;font-size:13px">would make it real: ${esc(c.what_would_make_it_real)}</div>` : ""}
    </div>
    <div class="right">
      ${meter("likelihood", c.likelihood)}${meter("impact", c.impact)}
      <div class="score">${(c.score ?? 0).toFixed(2)} <small>score</small></div>
    </div></div>`;
}
const meter = (lab, x) => `<div class="meter"><div class="lab"><span>${lab}</span><span>${(x ?? 0).toFixed(2)}</span></div>
  <div class="bar"><div class="fill" style="width:${Math.round((x || 0) * 100)}%"></div></div></div>`;

/* ---- transcript ---- */
function renderTranscript() {
  const t = B.transcript || {}; const v = $("#view-transcript");
  if (!t.rounds || !t.rounds.length) { v.innerHTML = empty("No Conference transcript for this run."); return; }
  v.innerHTML = `<h3 class="sec">The deliberation, round by round — ${esc(t.how || "")}${t.weak ? " · flagged weak" : ""}. Round 0 is the falsifier's scrutiny, before any score.</h3>` +
    t.rounds.map((r) => `<div class="round"><div class="round-h"><span class="n">round ${r.round}</span>
      <span class="l">${r.round === 0 ? "falsification" : "prioritizers judge the evidence"}</span></div>
      ${r.entries.map((e) => `<div class="utter ${roleClass(e.role)}">
        <div class="who">${esc(shortRole(e.role))}<span class="k">${esc(e.kind || "")}</span></div>
        <div class="say">${esc(e.reasoning)}</div></div>`).join("")}</div>`).join("");
}
const roleClass = (r) => (r || "").includes("falsif") ? "falsifier" : "";
const shortRole = (r) => (r || "").replace("prioritizer:", "");

/* ---- attacks ---- */
function renderAttacks() {
  const atks = (B.attacks && B.attacks.attacks) || []; const v = $("#view-attacks");
  if (!atks.length) { v.innerHTML = empty("No attacks were executed for this run."); return; }
  v.innerHTML = `<h3 class="sec">The attack pair's execution — every request stays in target space; the verdict rests on the evidence.</h3>` +
    atks.map((a) => `<div class="atk"><div class="atk-h">
      ${tag("out-" + (a.outcome || "inconclusive"), (a.outcome || "—") + (a.impact_grade ? " · " + a.impact_grade : ""))}
      <span class="cid">${esc(a.cluster_id)}</span><span class="sig">${esc(a.success_signal || "")}</span></div>
      <div class="atk-body">
        <div><div class="block"><h4>request / response</h4>${(a.evidence || []).map((e) => reqLine(e) + (e.snippet ? snippet(e.snippet) : "")).join("") || `<div class="hyp">no evidence captured</div>`}</div>
          ${a.reason ? `<div class="hyp" style="margin-top:10px">${esc(a.reason)}</div>` : ""}</div>
        <div class="atk-tele">${kvBlock({ requests: a.requests, total: ms((a.telemetry || {}).total_ms), "model time": ms((a.telemetry || {}).model_ms), "to verdict": ms((a.telemetry || {}).time_to_verdict_ms) }, "telemetry")}</div>
      </div></div>`).join("");
}

/* ---- analysis ---- */
function renderAnalysis() {
  const a = B.analysis || {}; const v = $("#view-analysis");
  const ph = a.phases || {}, llm = a.llm || {}, rq = a.requests || {};
  const roleRows = Object.entries(llm.by_role || {});
  const maxMs = Math.max(1, ...roleRows.map(([, r]) => r.ms));
  v.innerHTML = `<h3 class="sec">Run-level technical analysis — where the time and the traffic went.</h3>
    <div class="grid">
      ${stat(ms(a.duration_ms), "wall-clock duration")}
      ${stat(a.event_count || 0, "events recorded")}
      ${stat(llm.calls || 0, "model calls", "mean " + ms(llm.mean_ms) + " · total " + ms(llm.total_ms))}
      ${stat(rq.count || 0, "target requests", Object.entries(rq.statuses || {}).map(([s, n]) => `${n}×${s}`).join("  ") || "")}
    </div>
    <div class="stat" style="margin-top:12px"><div class="lab" style="margin-bottom:8px">events per phase</div>
      ${["recon", "conference", "attack"].map((p) => bar(p, ph[p] || 0, Math.max(1, ph.recon || 0, ph.conference || 0, ph.attack || 0), "var(--" + p + ")")).join("")}</div>
    <div class="stat" style="margin-top:12px"><div class="lab" style="margin-bottom:8px">model time by role</div>
      ${roleRows.map(([r, d]) => bar(r + " (" + d.calls + ")", d.ms, maxMs, "var(--recon)", ms(d.ms))).join("") || `<div class="hyp">no model calls recorded</div>`}</div>`;
}
const stat = (big, lab, sub) => `<div class="stat"><div class="big">${esc(big)}</div><div class="lab">${esc(lab)}</div>${sub ? `<div class="sub">${esc(sub)}</div>` : ""}</div>`;
const bar = (k, val, max, color, label) => `<div class="barrow"><span class="k">${esc(k)}</span>
  <span class="track2"><span class="f2" style="width:${Math.round(val / max * 100)}%;background:${color}"></span></span>
  <span class="v">${esc(label != null ? label : val)}</span></div>`;

/* ---- shared bits ---- */
const block = (h, inner) => `<div class="block"><h4>${esc(h)}</h4>${inner}</div>`;
const kvBlock = (obj, title) => block(title || "detail", `<dl class="kv">${Object.entries(obj).filter(([, v]) => v != null && v !== "").map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`);
const evList = (ev) => `<ul class="ev-ul">${(ev || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>`;
const reqLine = (e) => `<div class="reqline"><span class="verb">${esc(e.method || "GET")}</span><span class="u">${esc(pathOf(e.url))}</span><span class="st ${statusClass(e.status)}">${esc(e.status ?? "—")}</span></div>`;
const snippet = (s) => `<div class="snippet">${esc(s)}</div>`;
const tag = (cls, text) => `<span class="tag ${cls}">${esc(text)}</span>`;
const empty = (t) => `<div class="empty">${esc(t)}</div>`;
function hostOf(u) { if (!u) return "target"; try { return new URL(u).host; } catch { return u; } }
function pathOf(u) { if (!u) return ""; try { const x = new URL(u); return x.pathname + x.search; } catch { return u; } }

/* ---- navigation ---- */
function show(view) {
  ["replay", "findings", "transcript", "attacks", "analysis"].forEach((v) =>
    $("#view-" + v).classList.toggle("hidden", v !== view));
  [...$("#tabs").children].forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  if (view !== "replay" && PLAYING) togglePlay();
}
function wireTabs() { $("#tabs").addEventListener("click", (e) => { const v = e.target.dataset.view; if (v) show(v); }); }
function wireKeys() {
  document.addEventListener("keydown", (e) => {
    if (!$("#view-replay") || $("#view-replay").classList.contains("hidden")) return;
    if (e.key === "ArrowRight") { go(IDX + 1); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { go(IDX - 1); e.preventDefault(); }
    else if (e.key === " ") { togglePlay(); e.preventDefault(); }
  });
}

boot();
