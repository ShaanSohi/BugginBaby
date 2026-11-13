# Review UI restyle — design plan (for review; build nothing yet)

> A plan, not an implementation. It restyles the M6 Review UI to a higher craft bar using Apple's
> fluid-interface principles — **presentation only**. No data path, no store, no `data.py`, no
> safeguard, and no server behavior changes. Vanilla HTML/CSS/JS, **no new dependencies, no build step.**

## 0. Scope fence (read first)
- **Touches only** `static/index.html`, `static/app.css`, `static/app.js`.
- **Does not touch** `review/app.py`, `review/data.py`, the store schema, the event/view shaping in `views.py`, or any test that guards them. The server stays read-only and loopback-only; `test_review_server.py` keeps passing unchanged.
- **No new deps, no build step, no framework.** Springs and gestures are ~150 lines of hand-written `requestAnimationFrame` + Pointer Events, not Motion/Framer. The page stays a static file set served by the existing loopback server.
- **Keeps the identity.** Still the dark "flight recorder": graphite `#0e1116`, semantic verdict colors (green/red/amber), teal `#2ad4bf` playhead, IBM Plex Sans + Plex Mono. This is polish within that language, not a redesign.

## 1. Why restyle at all (purpose)
The Review UI is where a human reads what the swarm did and decides what to trust, promote (M7), and
calibrate (trainer). That makes it the project's **judgment surface** — its craft is not cosmetic; a
scrubbable, legible, honest replay is what makes a run *reviewable*. The restyle raises three things:
**the replay playhead** (the centerpiece), **material/depth hierarchy**, and **typography**.

## 2. The centerpiece — a grabbable, scrubbable replay playhead

Today the playhead is a transport with scrub and keyboard stepping. The restyle makes it feel
**physical**, per *Designing Fluid Interfaces*:

- **1:1 direct manipulation.** Pointer Events + `setPointerCapture`, respecting the **grab offset** (grab the playhead anywhere, it doesn't snap to center). Tracking continues when the pointer leaves the track bounds. (apple-design §2)
- **Continuous feedback.** The frame readout, phase band, and transcript enrichment update 1:1 *while scrubbing*, every move — never only on release. (§1)
- **Interruptible, always.** Auto-play is a spring toward the next frame's position; grabbing the playhead mid-advance **retargets from the live on-screen value**, never the logical target — no jump. Releasing hands the spring the pointer's release velocity. (§3, §5)
- **Momentum projection.** A flick projects a resting frame with the exponential-decay function `current + (v/1000)·d/(1−d)` (`d ≈ 0.998`) and snaps to the **nearest frame boundary** to that projection — a flick throws the timeline forward, it doesn't nudge one step. (§6)
- **Critically-damped spring by default** (`damping 1.0`, `response ~0.35`) for stepping/seek; a **slight bounce** (`damping ~0.8`) only on a momentum flick, because the gesture carried momentum. Springs are hand-written (position + velocity integrated per rAF frame), decomposed per-axis. (§4)
- **Rubber-band at the ends.** Scrubbing before frame 0 or past the last frame resists progressively rather than stopping dead. (§9)
- **Hinting.** Phase bands telegraph where a scrub is heading (the band under the playhead lights before the frame commits). (§8)

## 3. Materials & depth
- The transport bar and the view-switcher become **translucent chrome** (`backdrop-filter: blur() saturate()` over a semi-transparent graphite), content scrolling under — not opaque strips. Bright 1px top edge = light catching the material. (§12)
- **Scroll edge effects, not hard dividers:** a small blur/gradient mask where the event stream meets the floating transport, only where they actually overlap. (§12)
- **Material weight encodes hierarchy:** heavier material on the structural left rail (targets/runs), lighter on interactive chips (verdict filters). Never stack light-on-light. (§12)
- **Materialize, don't fade:** panels (findings detail, transcript expand) arrive by animating blur + scale together, reading as a real surface, not an opacity fade. (§12)

## 4. Typography
- **Size-specific tracking:** tighten the large run-title/verdict display (`letter-spacing: -0.02em`), body near `0`, a small positive bump on the Plex Mono micro-labels. No single `letter-spacing` across sizes. (§15)
- **Leading inverse to size:** tight on headings, looser on the transcript/evidence body. (§15)
- **`tabular-nums`** on every number that changes in place — frame counter, timestamps, likelihoods, request counts — so digits don't jitter while scrubbing. (§15)
- **Hierarchy from weight + size together**, not size alone; verdict words carry weight, not just color (also serves color-blind legibility).

## 5. View transitions
- View switches (replay ↔ findings ↔ attacks ↔ transcript ↔ analysis) use **interruptible spring cross-fades + a small slide along one axis**, enter and exit along the **same path** (spatial consistency, §7), anchored to the switcher. Grabbing another view mid-transition retargets from the live value.

## 6. Accessibility floor (non-negotiable, keeps the M6 floor)
- **`prefers-reduced-motion: reduce`** → springs/slides become short opacity cross-fades; the playhead still scrubs (comprehension motion stays), but no overshoot/momentum. (§14)
- **`prefers-reduced-transparency: reduce`** → translucent chrome becomes frosty/solid (raise bg opacity, drop blur). (§14)
- **`prefers-contrast: more`** → near-solid surfaces with defined contrasting borders. (§14)
- **Keyboard parity preserved:** the existing visible-focus + keyboard stepping (the accessibility floor committed in `aa073fa`) stays; every gesture has a keyboard equivalent. Verdict stays encoded by text/shape, not color alone.
- Animate only `transform`/`opacity`; `will-change` where motion is imminent; per-frame delta below the strobing threshold. (§11)

## 7. Build approach (when approved)
- **Interactive prototyping, per apple-design §17:** build the playhead spring against the live loopback server with the existing demo store, review it frame-by-frame, tune `response`/`damping`/projection by feel. "An interactive demo is worth a million static designs."
- **frontend-design** supplies the visual-direction discipline (typographic scale, the restrained graphite palette) so the result reads as intentional, not templated.
- Hand-written spring/gesture core (~150 lines) in `app.js`; everything else is CSS. Still one HTML + one CSS + one JS file, no bundler.

## 8. What stays true
Presentation-only. The restyle changes how a run *feels to read and scrub* — never what the data says,
where traffic can go, or what the server exposes. Every safeguard and structural test is untouched;
this plan does not qualify as a safeguard change and introduces no capability.

## 9. Where it slots
**Near-term M6 polish**, applied after M6 merges and before/alongside M7, since M7's promotion workflow
is driven from this same review surface. See the updated roadmap.
