"use strict";
// Review UI — reads the shaped run bundle (tonight a fixture; the held server will serve the same shapes)
// and renders an after-action review: run browser, replay transport, findings, transcript, attacks, analysis.

const $ = (s, r = document) => r.querySelector(s);
const el = (tag, cls, html) => { const n = document.createElement(tag); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };
const esc = (s) => String(s == null ? "" : s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const ms = (v) => v == null ? "—" : v >= 1000 ? (v / 1000).toFixed(v >= 10000 ? 0 : 1) + "s" : Math.round(v) + "ms";
const statusClass = (s) => s == null ? "" : "s" + String(s)[0];
const when = (iso) => { if (!iso) return "—"; try { return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); } catch { return iso; } };
// #8 Title-Case display helper — FRONTEND ONLY (views.py is untouched). snake_case / kebab-case -> spaced,
// each word capitalized. Applied to displayed titles/labels; the underlying data identifiers stay intact.
const titleCase = (s) => String(s == null ? "" : s).replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim()
  .replace(/\b\p{L}/gu, (c) => c.toUpperCase());

let DATA = null;       // the index: {targets, runs, bundles}
let B = null;          // the active run's bundle: {overview, replay, findings, transcript, attacks, analysis}
let CUR_RUN = null, STEPS = [];

// --- replay spring engine (hand-written rAF integrator + Pointer Events; no libraries) ---
let RN = 0;                              // step count
let rPos = 0, rVel = 0, rTarget = 0;     // position / velocity / target, in frame-units
let rDamp = 1.0, rResp = 0.35;           // active spring: damping ratio, response (seconds)
let rRaf = null, rLastT = 0;             // rAF handle + last frame timestamp
let rDragging = false, rPlaying = false, rPlayTimer = null;
let rGrab = 0, rHist = [];               // grab offset (px) + pointer history for release velocity
let rRendered = -1, rBands = null;       // last-rendered step index; phase -> band element
const REDUCE_MOTION = matchMedia("(prefers-reduced-motion: reduce)");
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));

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
  syncChrome();
  addEventListener("resize", syncChrome);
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
  syncChrome();
}
const vchip = (k, n) => `<span class="vchip ${k}"><span class="dot"></span><b>${n || 0}</b> ${k}</span>`;

/* ---- replay (centerpiece): a grabbable, scrubbable, spring-driven playhead ---- */
function renderReplay() {
  const track = $("#track"), bands = $("#bands");
  bands.innerHTML = "";
  RN = STEPS.length;
  const phases = (B.replay && B.replay.phases) || ["recon", "conference", "attack"];
  const counts = {}; STEPS.forEach((s) => counts[s.phase] = (counts[s.phase] || 0) + 1);
  const total = RN || 1;
  rBands = {};
  phases.forEach((p) => {
    const band = el("div", "band " + p); band.style.width = ((counts[p] || 0) / total * 100) + "%";
    band.appendChild(el("span", "cap", p));
    bands.appendChild(band); rBands[p] = band;
  });
  STEPS.forEach((s, i) => {
    const t = el("div", "tick" + (["confirmed", "refuted", "inconclusive"].includes(s.kind) ? " " + s.kind
      : ["report_saved", "rebuttal_posted", "consensus_reached", "plan_developed", "attack_started"].includes(s.kind) ? " key" : ""));
    t.style.left = (RN <= 1 ? 0 : (i / (RN - 1)) * 100) + "%";
    bands.appendChild(t);
  });
  $("#t-legend").innerHTML = ["recon", "conference", "attack"].map((p) =>
    `<i><span class="sw" style="background:var(--${p})"></span>${p}</i>`).join("");
  $("#t-start").onclick = () => seek(0); $("#t-end").onclick = () => seek(RN - 1);
  $("#t-prev").onclick = () => seek(Math.round(rTarget) - 1); $("#t-next").onclick = () => seek(Math.round(rTarget) + 1);
  $("#t-play").onclick = togglePlay;
  wirePlayhead(track);
  track.setAttribute("role", "slider");
  track.setAttribute("aria-label", "Replay position — drag to scrub, arrow keys to step, space to play");
  track.setAttribute("aria-valuemin", "1");
  track.setAttribute("aria-valuemax", String(RN || 1));
  track.tabIndex = 0;
  stopPlay(); rPos = rVel = rTarget = 0; rRendered = -1;
  renderFrame(STEPS[0]); rRendered = 0; paint();
}

// public seek (used by boot's deep-link and buttons): spring to an absolute frame
function go(i) { seek(i); }
function seek(i, opts = {}) {
  if (!RN) return;
  rTarget = clamp(i, 0, RN - 1);
  rResp = opts.resp || 0.35;
  rDamp = opts.damp || 1.0;
  if (opts.vel != null) rVel = opts.vel;
  ensureLoop();
}

function ensureLoop() { if (rRaf == null) { rLastT = performance.now(); rRaf = requestAnimationFrame(tick); } }
function cancelLoop() { if (rRaf != null) { cancelAnimationFrame(rRaf); rRaf = null; } }
function tick(now) {
  const dt = Math.min(0.032, (now - rLastT) / 1000) || 0; rLastT = now;
  if (!rDragging) {
    if (REDUCE_MOTION.matches) { rPos = rTarget; rVel = 0; }     // reduced motion: snap, no spring/overshoot
    else {
      const k = (2 * Math.PI / rResp) ** 2, c = 2 * rDamp * Math.sqrt(k);   // k=(2π/response)², c=2·ζ·√k
      rVel += (-k * (rPos - rTarget) - c * rVel) * dt;
      rPos += rVel * dt;
    }
    if (rPlaying && !REDUCE_MOTION.matches && Math.abs(rPos - rTarget) < 0.06 && Math.abs(rVel) < 0.6) {
      if (rTarget >= RN - 1) stopPlay(); else rTarget = Math.min(RN - 1, Math.round(rTarget) + 1);
    }
  }
  paint();
  const atRest = !rDragging && !rPlaying && Math.abs(rPos - rTarget) < 0.0015 && Math.abs(rVel) < 0.02;
  if (atRest) { rPos = rTarget; rVel = 0; paint(); rRaf = null; }
  else rRaf = requestAnimationFrame(tick);
}

function paint() {
  const track = $("#track"), head = $("#playhead");
  if (!track || !head) return;
  const w = track.clientWidth || 1;
  const frac = RN <= 1 ? 0 : rPos / (RN - 1);
  head.style.transform = `translateX(${clamp(frac * w, -7, w + 7)}px)`;   // rubber-band shows a few px past the ends
  const step = clamp(Math.round(rPos), 0, RN - 1);
  $("#t-counter").textContent = `${step + 1} / ${RN}`;
  track.setAttribute("aria-valuenow", String(step + 1));
  track.setAttribute("aria-valuetext", `step ${step + 1} of ${RN}: ${titleCase((STEPS[step] || {}).title || "")}`);
  if (step !== rRendered) {
    const prev = rRendered; rRendered = step;
    renderFrame(STEPS[step]);
    const f = $("#frame");   // materialize only on a settled/deliberate change — not during a drag or fast scrub (no strobe)
    if (f && !rDragging && !REDUCE_MOTION.matches && Math.abs(rVel) < 3) f.classList.add("materialize");
    if (prev >= 0) flashVerdict(STEPS[step]);
  }
  if (rBands) highlightBands(step, clamp(Math.round(rTarget), 0, RN - 1));
}

function highlightBands(step, tgt) {
  const curP = (STEPS[step] || {}).phase, tgtP = (STEPS[tgt] || {}).phase;
  for (const p in rBands) {
    rBands[p].classList.toggle("live", p === curP);
    rBands[p].classList.toggle("telegraph", p === tgtP && tgtP !== curP);
  }
}

function flashVerdict(step) {
  const kind = (step || {}).kind;
  if (!["confirmed", "refuted", "inconclusive"].includes(kind)) return;
  const chip = document.querySelector(".vchip." + kind);
  if (!chip) return;
  chip.classList.remove("pop"); void chip.offsetWidth; chip.classList.add("pop");  // re-trigger the pop
}
function syncChrome() {   // publish the floating-chrome height so the transport can stick just beneath it
  const c = $("#chrome");
  if (c) document.documentElement.style.setProperty("--chrome-h", c.offsetHeight + "px");
}

/* pointer: 1:1 drag respecting grab-offset, velocity handoff, momentum projection, rubber-band */
const PROJECT = (v) => (v / 1000) * 0.998 / (1 - 0.998);   // Apple's exponential-decay projection → frames of momentum
const GRAB_PAD = 22;                                       // px within which a press "grabs the head" (keeps its offset)
function rubberFrames(over) { const dim = Math.max(1, RN - 1), c = 0.55; return (over * dim * c) / (dim + c * over); }
function wirePlayhead(track) {
  if (track._wired) return; track._wired = true;
  const frameAt = (px, w) => {
    let f = w <= 0 ? 0 : px / w * (RN - 1);
    if (f < 0) f = -rubberFrames(-f);
    else if (f > RN - 1) f = (RN - 1) + rubberFrames(f - (RN - 1));
    return f;
  };
  track.addEventListener("pointerdown", (e) => {
    if (RN <= 1) return; e.preventDefault(); track.focus();
    try { track.setPointerCapture(e.pointerId); } catch {}
    cancelLoop(); stopPlay(); rDragging = true;           // grabbing mid-motion reads the live on-screen value (no jump)
    const r = track.getBoundingClientRect();
    const headPx = clamp(RN <= 1 ? 0 : rPos / (RN - 1), 0, 1) * r.width;
    const ptr = e.clientX - r.left;
    rGrab = Math.abs(ptr - headPx) <= GRAB_PAD ? ptr - headPx : 0;   // near the head → keep offset; elsewhere → seek to finger
    rHist = [{ t: e.timeStamp, p: rPos }];
    rPos = frameAt(ptr - rGrab, r.width); rVel = 0; paint();
  });
  track.addEventListener("pointermove", (e) => {
    if (!rDragging) return;
    const r = track.getBoundingClientRect();
    rPos = frameAt((e.clientX - r.left) - rGrab, r.width); paint();
    rHist.push({ t: e.timeStamp, p: rPos }); if (rHist.length > 6) rHist.shift();
  });
  const end = (e) => {
    if (!rDragging) return; rDragging = false;
    try { track.releasePointerCapture(e.pointerId); } catch {}
    const a = rHist[0], b = rHist[rHist.length - 1], span = (b.t - a.t) / 1000;
    const v = span > 0 ? (b.p - a.p) / span : 0;                      // release velocity (frames/sec)
    const projected = REDUCE_MOTION.matches ? rPos : rPos + PROJECT(v);
    const tgt = clamp(Math.round(projected), 0, RN - 1);             // snap to the frame nearest the projected landing
    const flick = Math.abs(v) > 2.2;                                 // a real flick carried momentum → allow a little bounce
    seek(tgt, { vel: v, damp: flick ? 0.8 : 1.0, resp: 0.35 });
  };
  track.addEventListener("pointerup", end);
  track.addEventListener("pointercancel", end);
}

/* auto-play: a critically-damped spring that retargets to the next frame; space toggles */
function togglePlay() { rPlaying ? stopPlay() : startPlay(); }
function startPlay() {
  if (RN <= 1) return;
  rPlaying = true; const b = $("#t-play"); b.textContent = "❚❚"; b.setAttribute("aria-label", "Pause");
  if (Math.round(rPos) >= RN - 1) { rPos = 0; rTarget = 0; }         // at the end → restart from 0
  if (REDUCE_MOTION.matches) {
    rPlayTimer = setInterval(() => {
      if (Math.round(rPos) >= RN - 1) return stopPlay();
      rTarget = Math.min(RN - 1, Math.round(rPos) + 1); rPos = rTarget; paint();
    }, 650);
  } else { rTarget = Math.min(RN - 1, Math.round(rPos) + 1); ensureLoop(); }
}
function stopPlay() {
  rPlaying = false; if (rPlayTimer) { clearInterval(rPlayTimer); rPlayTimer = null; }
  const b = $("#t-play"); if (b) { b.textContent = "▶"; b.setAttribute("aria-label", "Play"); }
}
function renderFrame(s) {
  if (!s) return;
  const f = $("#frame"); f.className = "frame " + s.phase;
  const reasoning = s.reasoning
    ? `<div class="reasoning">${esc(s.reasoning)}</div>`
    : `<div class="reasoning none">no reasoning recorded for this step</div>`;
  f.innerHTML = `
    <div class="fhead"><span class="pill ${s.phase}">${esc(titleCase(s.phase))}</span>
      <span class="agent">${esc(s.agent)}</span></div>
    <h2>${esc(titleCase(s.title))}</h2>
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
    ${findingsField(rows)}
    <div class="board">${rows.map(fcard).join("")}</div>`;
}

// STRETCH (frontend-only): the likelihood×impact priority field. Uses only fields the bundle already
// carries (likelihood, impact, outcome, score) — no data/views change. Teal stays reserved for the playhead;
// marks use the verdict palette + shape (filled=confirmed, hollow=refuted, ring=inconclusive, faint=not executed).
function findingsField(rows) {
  const pts = rows.filter((c) => c.likelihood != null && c.impact != null);
  if (!pts.length) return "";
  const W = 520, H = 320, L = 46, R = 16, T = 16, Bm = 42;
  const pw = W - L - R, ph = H - T - Bm;
  const X = (l) => L + l * pw, Y = (i) => T + (1 - i) * ph;
  const grid = [0, .25, .5, .75, 1];
  const gx = grid.map((g) => `<line x1="${X(g).toFixed(1)}" y1="${T}" x2="${X(g).toFixed(1)}" y2="${T + ph}" class="ff-grid"/>`).join("");
  const gy = grid.map((g) => `<line x1="${L}" y1="${Y(g).toFixed(1)}" x2="${L + pw}" y2="${Y(g).toFixed(1)}" class="ff-grid"/>`).join("");
  const xlab = [0, .5, 1].map((g) => `<text x="${X(g).toFixed(1)}" y="${T + ph + 16}" class="ff-ax" text-anchor="middle">${g}</text>`).join("");
  const ylab = [0, .5, 1].map((g) => `<text x="${L - 8}" y="${(Y(g) + 3).toFixed(1)}" class="ff-ax" text-anchor="end">${g}</text>`).join("");
  const marks = pts.map((c) => {
    const x = X(c.likelihood), y = Y(c.impact), r = 6 + (c.score || 0) * 5;
    const out = c.outcome || "none";
    const inner = out === "inconclusive" ? `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.4" class="ff-dot ff-inconclusive"/>` : "";
    const right = x > W * 0.6;   // keep long labels inside the viewBox: flip to the left near the right edge
    const label = `<text x="${((right ? x - r - 5 : x + r + 5)).toFixed(1)}" y="${(y + 3).toFixed(1)}" class="ff-lab" text-anchor="${right ? "end" : "start"}">${esc(c.cluster_id)}</text>`;
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" class="ff-mark ff-${out}"><title>${esc(c.cluster_id)} — likelihood ${c.likelihood}, impact ${c.impact}, ${esc(c.outcome || "not executed")}</title></circle>${inner}${label}`;
  }).join("");
  return `<div class="ff-wrap">
    <div class="ff-head"><span>likelihood × impact — priority field (up and to the right = higher priority)</span>
      <span class="ff-legend"><i class="l-confirmed"></i>confirmed<i class="l-refuted"></i>refuted<i class="l-inconclusive"></i>inconclusive<i class="l-none"></i>not executed</span></div>
    <svg viewBox="0 0 ${W} ${H}" class="ff-svg" role="img" aria-label="Scatter of clusters by likelihood on x and impact on y, marked by attack outcome">
      ${gx}${gy}
      <text x="${(L + pw / 2).toFixed(1)}" y="${H - 4}" class="ff-axttl" text-anchor="middle">likelihood →</text>
      <text transform="translate(13 ${(T + ph / 2).toFixed(1)}) rotate(-90)" class="ff-axttl" text-anchor="middle">impact ↑</text>
      ${xlab}${ylab}${marks}
    </svg>
  </div>`;
}
function fcard(c) {
  const pct = (x) => Math.round((x || 0) * 100);
  return `<div class="fcard"><div>
      <div class="vc">${esc(titleCase(c.cluster_id))}</div>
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
      <span class="cid">${esc(titleCase(a.cluster_id))}</span><span class="sig">${esc(a.success_signal || "")}</span></div>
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
  ["replay", "findings", "transcript", "attacks", "analysis"].forEach((v) => {
    const n = $("#view-" + v);
    if (v === view) {
      n.classList.remove("hidden");
      if (!REDUCE_MOTION.matches) {   // enter along one axis; interruptible (re-switching just restarts from the live value)
        n.classList.add("entering");
        requestAnimationFrame(() => requestAnimationFrame(() => n.classList.remove("entering")));
      }
    } else { n.classList.add("hidden"); n.classList.remove("entering"); }
  });
  [...$("#tabs").children].forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  if (view !== "replay" && rPlaying) stopPlay();
}
function wireTabs() { $("#tabs").addEventListener("click", (e) => { const v = e.target.dataset.view; if (v) show(v); }); }
function wireKeys() {
  document.addEventListener("keydown", (e) => {
    const rv = $("#view-replay");
    if (!rv || rv.classList.contains("hidden")) return;
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    const cur = Math.round(rTarget);
    if (e.key === "ArrowRight") { seek(cur + 1, { resp: 0.3 }); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { seek(cur - 1, { resp: 0.3 }); e.preventDefault(); }
    else if (e.key === "Home") { seek(0); e.preventDefault(); }
    else if (e.key === "End") { seek(RN - 1); e.preventDefault(); }
    else if (e.key === " ") { togglePlay(); e.preventDefault(); }
  });
}

boot();
