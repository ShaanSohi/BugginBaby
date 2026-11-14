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
let rFast = false, rSettleAt = 0;        // #1 playback: fast-forward flag + per-frame dwell clock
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
  renderRail(); wireTabs(); wireKeys(); wireAccordions(); startRailRain();
  const q = new URLSearchParams(location.search);          // deep-link a run / view / replay step
  const want = q.get("run");
  const first = DATA.runs.find((r) => r.run_id === want) || DATA.runs[0];
  await selectRun(first.run_id);
  if (q.get("step") != null) go(parseInt(q.get("step"), 10) || 0);
  const view = q.get("view");
  show(VIEWS().includes(view) ? view : "replay");
  syncChrome();
  addEventListener("resize", syncChrome);
}

async function selectRun(id) {
  CUR_RUN = id;
  B = await loadRun(id);
  STEPS = (B.replay && B.replay.steps) || [];
  renderRunbar(); renderReplay(); renderFindings(); renderLab(); renderTranscript(); renderAttacks(); renderSwarm(); renderAnalysis();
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

// #5 hand-written "green console / matrix rain" behind the left rail only. Low opacity (set in CSS),
// slow cadence, confined to the rail canvas, content sits above it. OFF under prefers-reduced-motion.
function startRailRain() {
  const cv = document.getElementById("rail-bg"); if (!cv) return;
  const rail = cv.parentElement, ctx = cv.getContext("2d"); if (!ctx) return;
  const FONT = 13, STEP = 16, dpr = Math.min(2, window.devicePixelRatio || 1);
  const GLYPHS = "01ｱｲｳｴｵｶｷｸｹﾊﾋﾌ<>/{}$#*+=".split("");
  let cols = [], W = 0, H = 0;
  function resize() {
    W = rail.clientWidth; H = rail.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.font = FONT + "px monospace";
    cols = Array.from({ length: Math.ceil(W / STEP) }, () => Math.floor(Math.random() * -H / FONT));
  }
  resize(); addEventListener("resize", resize);
  if (REDUCE_MOTION.matches) { return; }            // reduced motion → leave the canvas blank, no animation
  let last = 0;
  (function frame(t) {
    if (REDUCE_MOTION.matches) { ctx.clearRect(0, 0, W, H); return; }
    if (t - last >= 90) {                            // deliberately slow
      last = t;
      ctx.fillStyle = "rgba(3,3,3,0.26)"; ctx.fillRect(0, 0, W, H);   // fade trail toward the base
      for (let i = 0; i < cols.length; i++) {
        const y = cols[i] * FONT;
        ctx.fillStyle = Math.random() < 0.08 ? "rgba(120,230,170,0.9)" : "rgba(47,168,102,0.7)";  // head brighter
        ctx.fillText(GLYPHS[(Math.random() * GLYPHS.length) | 0], i * STEP, y);
        cols[i] = (y > H && Math.random() > 0.975) ? 0 : cols[i] + 1;
      }
    }
    requestAnimationFrame(frame);
  })(0);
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
  $("#t-fast").onclick = toggleFast;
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
      if (rTarget >= RN - 1) stopPlay();                 // reached a frame — dwell before advancing (slow by default; #1)
      else if (!rSettleAt) rSettleAt = now;
      else if (now - rSettleAt >= (rFast ? 70 : 760)) { rTarget = Math.min(RN - 1, Math.round(rTarget) + 1); rSettleAt = 0; }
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

/* auto-play (#1): a comfortable watch pace by default (▶), with a faster pass on ⏩.
   Each frame springs into place then dwells (760ms normal / 70ms fast) before advancing. Space = normal play. */
function togglePlay() { (rPlaying && !rFast) ? stopPlay() : startPlay(false); }
function toggleFast() { (rPlaying && rFast) ? stopPlay() : startPlay(true); }
function startPlay(fast) {
  if (RN <= 1) return;
  rFast = !!fast; rPlaying = true; rSettleAt = 0;
  if (Math.round(rPos) >= RN - 1) { rPos = 0; rTarget = 0; }         // at the end → restart from 0
  if (REDUCE_MOTION.matches) {
    rPlayTimer = setInterval(() => {
      if (Math.round(rPos) >= RN - 1) return stopPlay();
      rTarget = Math.min(RN - 1, Math.round(rPos) + 1); rPos = rTarget; paint();
    }, rFast ? 360 : 950);
  } else { rTarget = Math.min(RN - 1, Math.round(rPos) + 1); ensureLoop(); }
  setPlayButtons();
}
function stopPlay() {
  rPlaying = false; rFast = false; rSettleAt = 0;
  if (rPlayTimer) { clearInterval(rPlayTimer); rPlayTimer = null; }
  setPlayButtons();
}
function setPlayButtons() {
  const p = $("#t-play"), f = $("#t-fast"), playing = rPlaying && !rFast, fasting = rPlaying && rFast;
  if (p) { p.textContent = playing ? "❚❚" : "▶"; p.setAttribute("aria-label", playing ? "Pause" : "Play"); p.classList.toggle("active", playing); }
  if (f) { f.setAttribute("aria-label", fasting ? "Pause fast-forward" : "Fast-forward"); f.classList.toggle("active", fasting); }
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

/* ---- findings: ranked scoreboard (#2) — replaces the 2D likelihood×impact scatter ---- */
function renderFindings() {
  const raw = (B.findings && B.findings.clusters) || [];
  const v = $("#view-findings");
  if (!raw.length) { v.innerHTML = empty("No clusters were ranked for this run."); return; }
  const rows = [...raw].sort((a, b) => (b.score || 0) - (a.score || 0));   // rank by score (likelihood × impact)
  v.innerHTML = `<h3 class="sec">Clusters ranked by score (likelihood × impact) — the Conference's priority call, with the attack-pair's verdict. Click a row for its detail.</h3>
    <div class="sb" role="table">
      <div class="sb-head" role="row"><span>#</span><span>Cluster</span><span>Outcome</span><span class="num">Likelihood</span><span class="num">Impact</span><span class="num">Score</span></div>
      ${rows.map(sbRow).join("")}
    </div>`;
}
function sbRow(c, i) {
  const out = c.outcome || "none";
  const outLabel = c.outcome ? titleCase(c.outcome) + (c.impact_grade ? " · " + c.impact_grade : "") : "Not Executed";
  const num = (x) => x == null ? "—" : Number(x).toFixed(2);
  const detail = `<div class="sb-detail acc-panel hidden">
      <div class="sb-badges">
        ${tag("sup-" + (c.support || "na"), "support: " + (c.support || "—"))}
        ${c.learning_value != null ? tag("learn", "learning value " + c.learning_value) : ""}
      </div>
      ${c.rebuttal_answer ? `<div class="sb-hyp">${esc(c.rebuttal_answer)}</div>` : ""}
      ${c.what_would_make_it_real ? `<div class="sb-hyp sub">Would make it real: ${esc(c.what_would_make_it_real)}</div>` : ""}
    </div>`;
  return `<div class="sb-row${i === 0 ? " top" : ""}" role="row">
      <button class="sb-main acc-trigger" aria-expanded="false" aria-label="${esc(titleCase(c.cluster_id))}, ${esc(outLabel)}, score ${num(c.score)} — toggle detail">
        <span class="rank">${i + 1}</span>
        <span class="name">${esc(titleCase(c.cluster_id))}</span>
        <span class="out ${out}">${esc(outLabel)}</span>
        <span class="num">${num(c.likelihood)}</span>
        <span class="num">${num(c.impact)}</span>
        <span class="num score">${num(c.score)}</span>
      </button>
      ${detail}
    </div>`;
}

/* ---- Lab: predicted vs reality re-score (#6) ---- */
// Explicit re-score rule: confirmed -> Realized (keep predicted); refuted -> Over-rated (-> 0);
// inconclusive -> Partial (x0.5); not executed -> flagged/untested (x0.5). Frontend-only over findings_board.
function labRescore(c) {
  const p = c.score != null ? c.score : (c.likelihood || 0) * (c.impact || 0);
  if (c.outcome === "confirmed") return { p, actual: p, label: "Realized", cls: "confirmed" };
  if (c.outcome === "refuted") return { p, actual: 0, label: "Over-rated → ~0", cls: "refuted" };
  if (c.outcome === "inconclusive") return { p, actual: p * 0.5, label: "Partial", cls: "inconclusive" };
  return { p, actual: p * 0.5, label: "Untested — flagged", cls: "none" };   // outcome null = not executed
}
function renderLab() {
  const raw = (B.findings && B.findings.clusters) || [];
  const v = $("#view-lab");
  if (!raw.length) { v.innerHTML = empty("No clusters to re-score for this run."); return; }
  const predRank = new Map([...raw].sort((a, b) => (b.score || 0) - (a.score || 0)).map((c, i) => [c.cluster_id, i + 1]));
  const rows = raw.map((c) => ({ c, ...labRescore(c), pr: predRank.get(c.cluster_id) }))
    .sort((a, b) => b.actual - a.actual || b.p - a.p);
  rows.forEach((r, i) => r.rr = i + 1);
  const maxp = Math.max(0.0001, ...rows.map((r) => Math.max(r.p, r.actual)));
  v.innerHTML = `<h3 class="sec">Lab results — the Conference's predicted priority (likelihood × impact) re-scored by what the attack phase actually did, re-ranked by reality.</h3>
    <div class="lab-rule">Re-score rule: <b>confirmed</b> → realized (kept) · <b>refuted</b> → over-rated (→ 0) · <b>inconclusive</b> → partial (×½) · <b>not executed</b> → flagged, untested (×½).</div>
    <div class="lab" role="table">
      <div class="lab-head" role="row"><span>#</span><span>Cluster</span><span>Outcome</span><span class="num">Predicted</span><span>Reality</span><span class="num">Actual</span><span class="num">Δ Rank</span></div>
      ${rows.map((r) => labRow(r, maxp)).join("")}
    </div>
    <div class="lab-caveat">“Actual” is the attack pair's own adjudication of this run — ground-truth for this sealed lab, not absolute truth.</div>`;
}
function labRow(r, maxp) {
  const c = r.c, num = (x) => x == null ? "—" : Number(x).toFixed(2);
  const d = r.pr - r.rr;
  const delta = d > 0 ? "↑ " + d : d < 0 ? "↓ " + (-d) : "—";
  const dcls = d > 0 ? "up" : d < 0 ? "down" : "flat";
  const bar = (val, cls) => `<span class="lab-bar ${cls}"><span style="width:${Math.round(val / maxp * 100)}%"></span></span>`;
  return `<div class="lab-row" role="row">
      <span class="rank">${r.rr}</span>
      <span class="name">${esc(titleCase(c.cluster_id))}</span>
      <span class="out ${c.outcome || "none"}">${c.outcome ? titleCase(c.outcome) : "Not Executed"}</span>
      <span class="num lab-pred">${num(r.p)} ${bar(r.p, "pred")}</span>
      <span class="lab-reality ${r.cls}">${esc(r.label)}</span>
      <span class="num lab-act">${num(r.actual)} ${bar(r.actual, r.cls)}</span>
      <span class="num lab-delta ${dcls}">${delta}</span>
    </div>`;
}

/* ---- transcript ---- */
function renderTranscript() {
  const t = B.transcript || {}; const v = $("#view-transcript");
  if (!t.rounds || !t.rounds.length) { v.innerHTML = empty("No Conference transcript for this run."); return; }
  v.innerHTML = `<h3 class="sec">The deliberation, round by round — ${esc(t.how || "")}${t.weak ? " · flagged weak" : ""}. Round 0 is the falsifier's scrutiny, before any score. Each entry is tagged with its AI role / leaning (same vocabulary as Swarm).</h3>
    <div class="tr-legend"><span class="role-tag falsifier">Falsifier</span><span class="role-tag prioritizer">Prioritizer · Leaning</span><span class="tr-note">leaning is shown where the entry records it; finer persona is not recorded (same gap as Swarm).</span></div>` +
    t.rounds.map((r) => `<div class="round"><div class="round-h"><span class="n">round ${r.round}</span>
      <span class="l">${r.round === 0 ? "falsification" : "prioritizers judge the evidence"}</span></div>
      ${r.entries.map((e) => { const info = agentInfo(e.role);
        return `<div class="utter ${info.kind}">
          <div class="who"><span class="role-tag ${info.kind}">${esc(info.role)}${info.persona ? " · " + esc(titleCase(info.persona)) : ""}</span><span class="k">${esc(e.kind || "")}</span></div>
          <div class="say">${esc(e.reasoning)}</div></div>`; }).join("")}</div>`).join("");
}

/* ---- attacks ---- */
function renderAttacks() {
  const atks = (B.attacks && B.attacks.attacks) || []; const v = $("#view-attacks");
  if (!atks.length) { v.innerHTML = empty("No attacks were executed for this run."); return; }
  v.innerHTML = `<h3 class="sec">The attack pair's execution — every request stays in target space; the verdict rests on the evidence. Click an attack to expand it.</h3>` +
    atks.map(atkRow).join("");
}
// #3 each attack is a collapsible accordion: collapsed = vector + outcome + one-line summary;
// expanded = the full target-space request/response + reason + telemetry. Uses the shared wireAccordions().
function atkRow(a) {
  const outcome = a.outcome || "inconclusive";
  const outLabel = titleCase(outcome) + (a.impact_grade ? " · " + a.impact_grade : "");
  const name = titleCase(a.cluster_id);
  const evidence = (a.evidence || []).map((e) => reqLine(e) + (e.snippet ? snippet(e.snippet) : "")).join("")
    || `<div class="hyp">no evidence captured</div>`;
  return `<div class="atk">
      <button class="atk-main acc-trigger" aria-expanded="false" aria-label="${esc(name)}, ${esc(outLabel)} — toggle detail">
        ${tag("out-" + outcome, outLabel)}
        <span class="cid">${esc(name)}</span>
        <span class="sig">${esc(a.success_signal || "")}</span>
        <span class="chev" aria-hidden="true"></span>
      </button>
      <div class="atk-body acc-panel hidden">
        <div><div class="block"><h4>request / response</h4>${evidence}</div>
          ${a.reason ? `<div class="hyp" style="margin-top:10px">${esc(a.reason)}</div>` : ""}</div>
        <div class="atk-tele">${kvBlock({ requests: a.requests, total: ms((a.telemetry || {}).total_ms), "model time": ms((a.telemetry || {}).model_ms), "to verdict": ms((a.telemetry || {}).time_to_verdict_ms) }, "telemetry")}</div>
      </div>
    </div>`;
}

/* ---- agent vocabulary (shared by Swarm #2 and the transcript tags #4) ---- */
// Parse the role + persona/leaning that the agent id / transcript role already encodes
// ("security_misconfiguration.recon_maximalist", "prioritizer.conservative", "prioritizer:conservative").
const CONTROL_NAMES = { orchestrator: "Orchestrator", governor: "Governor", conference: "Conference", panel: "Panel" };
function agentInfo(a) {
  const raw = String(a == null ? "" : a);
  const i = raw.search(/[.:]/);
  const head = i < 0 ? raw : raw.slice(0, i);
  const tail = i < 0 ? "" : raw.slice(i + 1);
  if (!tail) {
    if (head === "falsifier") return { raw, role: "Falsifier", persona: null, kind: "falsifier" };
    if (CONTROL_NAMES[head]) return { raw, role: CONTROL_NAMES[head], persona: null, kind: "control", safeguard: head === "governor" };
    return { raw, role: raw ? titleCase(head) : "Agent", persona: null, kind: "worker" };
  }
  if (head === "prioritizer") return { raw, role: "Prioritizer", persona: tail, kind: "prioritizer" };
  if (head === "attack") return { raw, role: "Attack", persona: tail, kind: "attack", cluster: tail };
  return { raw, role: "Ideator", persona: tail, kind: "ideator", cluster: head };   // <cluster>.<persona>
}

/* ---- Swarm: per-phase agent graph (#2) — strictly from recorded events ---- */
function swarmParallelism(members) {
  if (members.length <= 1) return "solo";
  const multi = members.some((m) => m.max > m.min);
  const maxMin = Math.max(...members.map((m) => m.min));
  const minMax = Math.min(...members.map((m) => m.max));
  if (multi && maxMin < minMax) return "parallel";                      // time-spans genuinely overlap
  if (members.every((m) => m.max === m.min)) return "unknown";          // single-point events — can't tell
  return "sequential";                                                  // ordered, non-overlapping
}
// sub-millisecond parse: the event ts carries microseconds ("...:28.187357+00:00"); Date.parse would
// truncate them to whole ms and erase the overlap that distinguishes parallel from sequential.
function tsMs(s) {
  const m = /T(\d\d):(\d\d):(\d\d)(?:\.(\d+))?/.exec(s && s.ts || "");
  if (!m) return null;
  return ((+m[1] * 60 + +m[2]) * 60 + +m[3]) * 1000 + parseFloat("0." + (m[4] || "0")) * 1000;
}
function swarmModel() {
  const phases = (B.replay && B.replay.phases) || ["recon", "conference", "attack"];
  return phases.map((ph) => {
    const agents = new Map();
    STEPS.filter((s) => s.phase === ph).forEach((s) => {
      const key = s.agent || "?";
      let a = agents.get(key);
      if (!a) { a = { info: agentInfo(key), count: 0, min: Infinity, max: -Infinity }; agents.set(key, a); }
      a.count++; const t = tsMs(s); if (t != null) { a.min = Math.min(a.min, t); a.max = Math.max(a.max, t); }
    });
    const list = [...agents.values()];
    const control = list.filter((a) => a.info.kind === "control").sort((a, b) => a.min - b.min);
    const byKind = new Map();
    list.filter((a) => a.info.kind !== "control").forEach((a) => {
      if (!byKind.has(a.info.kind)) byKind.set(a.info.kind, []); byKind.get(a.info.kind).push(a);
    });
    const groups = [...byKind.values()].map((members) => {
      members.sort((x, y) => x.min - y.min);
      return { members, gmin: Math.min(...members.map((m) => m.min)), par: swarmParallelism(members) };
    }).sort((a, b) => a.gmin - b.gmin);
    return { phase: ph, control, groups, count: list.length };
  });
}
function swarmNode(a) {
  return `<div class="sw-node ${a.info.kind}${a.info.safeguard ? " safeguard" : ""}">
      <div class="sw-role">${esc(a.info.role)}</div>
      <div class="sw-persona">${a.info.persona ? esc(titleCase(a.info.persona)) : '<span class="na">persona not recorded</span>'}</div>
      <div class="sw-ev">${a.count} event${a.count === 1 ? "" : "s"}</div>
    </div>`;
}
function renderSwarm() {
  const v = $("#view-swarm");
  if (!STEPS.length) { v.innerHTML = empty("No events recorded for this run."); return; }
  const parTag = { parallel: "‖ parallel", sequential: "→ sequential", unknown: "◦ concurrency not recorded", solo: "• ran alone" };
  v.innerHTML = `<h3 class="sec">The swarm, per phase — the agents this run actually used, read from the recorded events (agent id, persona, timestamps). Only what the run recorded; nothing inferred beyond the timeline.</h3>
    <div class="sw-legend">
      <span><i class="k-ctl"></i>control</span><span><i class="k-ide"></i>ideator</span><span><i class="k-pri"></i>prioritizer</span><span><i class="k-fal"></i>falsifier</span><span><i class="k-atk"></i>attack</span>
      <span class="sep"></span>
      <span>‖ parallel (overlapping timestamps)</span><span>→ sequential</span><span>◦ concurrency not recorded</span>
    </div>
    <div class="swarm">${swarmModel().map((p) => `
      <section class="sw-phase ${p.phase}">
        <header class="sw-ph-h"><span class="sw-dot"></span>${titleCase(p.phase)} <em>${p.count} agent${p.count === 1 ? "" : "s"}</em></header>
        ${p.control.length ? `<div class="sw-lane"><div class="sw-lane-l">control</div><div class="sw-nodes">${p.control.map(swarmNode).join("")}</div></div>` : ""}
        ${p.groups.map((g) => `<div class="sw-group" data-par="${g.par}"><div class="sw-gtag">${parTag[g.par] || ""}</div><div class="sw-nodes">${g.members.map(swarmNode).join("")}</div></div>`).join("")}
      </section>`).join("")}</div>
    <div class="lab-caveat">Parallelism is inferred only where agents' recorded time-spans overlap (e.g. the prioritizers). Single-event agents (the recon ideators) are logged one at a time, so their concurrency is not distinguishable from the timeline — shown grouped, not claimed parallel. Exposing per-agent spans or an explicit parallel-group id in <b>views.py</b> would make this exact; views.py is not changed here.</div>`;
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
const VIEWS = () => [...$("#tabs").querySelectorAll("button[data-view]")].map((b) => b.dataset.view);
function show(view) {
  VIEWS().forEach((v) => {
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
// shared accordion: a <button class="acc-trigger"> toggles its next-sibling .acc-panel (scoreboard rows, attacks)
function wireAccordions() {
  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".acc-trigger");
    if (!btn) return;
    const open = btn.getAttribute("aria-expanded") === "true";
    btn.setAttribute("aria-expanded", String(!open));
    const panel = btn.nextElementSibling;
    if (panel && panel.classList.contains("acc-panel")) panel.classList.toggle("hidden", open);
  });
}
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
