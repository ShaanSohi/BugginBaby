"""Read-only calibration metrics over labeled examples (docs/TRAINER_PLAN.md §5; firehose §50/§34/§77/§117).

Pure functions over the `LabeledExample` list that `extract.py` produces. They MEASURE how honest the judges are
against the lab's ground truth; they calibrate nothing, edit no prompt/band/judge, and are wired into no live
decision. No network, no LabClient, no governor import.

The conclusive-join (TRAINER_PLAN §2): only `confirmed`/`refuted` carry the support/likelihood signal.
`inconclusive` is kept as its own class and is NEVER folded into `refuted` (the lab couldn't decide is not the lab
deciding "not real"); it is reported separately as the inconclusive rate.

Every number here inherits one caveat: the lab "outcome" is the attack pair's adjudication, not ground truth
(TRAINER_PLAN §131). See CAVEAT.
"""
from bugginbaby.review import views
from bugginbaby.review.data import ReviewData

CAVEAT = ("'actual'/label = the attack pair's own adjudication of its run against the sealed lab, "
          "NOT absolute ground truth; every calibration number inherits that uncertainty.")

_BANDS = ("no", "partial", "yes")   # the support verdicts, low-confidence to high


def conclusive(examples):
    """The conclusive-join: only examples the lab actually decided (confirmed/refuted) carry calibration signal."""
    return [e for e in examples if e.label_outcome in ("confirmed", "refuted")]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion k/n. Degrades to the whole interval (0,1) when n == 0.
    Preferred over the normal approximation because it behaves at the extremes (small n, p near 0 or 1)."""
    if n <= 0:
        return (0.0, 1.0)
    k = max(0, min(k, n))   # an out-of-range count clamps into [0, n] rather than making the radicand negative
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    margin = (z / denom) * (p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5
    return (max(0.0, center - margin), min(1.0, center + margin))


def _band_stats(band: str, examples) -> dict:
    in_band = [e for e in examples if e.support == band]
    conf = [e for e in in_band if e.label_outcome == "confirmed"]
    ref = [e for e in in_band if e.label_outcome == "refuted"]
    incon = [e for e in in_band if e.label_outcome == "inconclusive"]
    n_conc = len(conf) + len(ref)
    rate = len(conf) / n_conc if n_conc else None
    false_rate = len(ref) / n_conc if n_conc else None
    liks = [e.clamped_likelihood for e in (conf + ref) if e.clamped_likelihood is not None]
    lo, hi = wilson(len(conf), n_conc)
    return {
        "support": band,
        "n": len(in_band),
        "n_conclusive": n_conc,
        "n_confirmed": len(conf),
        "n_refuted": len(ref),
        "n_inconclusive": len(incon),
        "confirmation_rate": rate,
        "false_rate": false_rate,
        "mean_likelihood": (sum(liks) / len(liks)) if liks else None,
        "wilson_lo": lo,
        "wilson_hi": hi,
    }


def per_band_calibration(examples) -> dict[str, dict]:
    """Per support band (no/partial/yes): the observed lab-confirmation rate (with a Wilson interval) against the
    judge's mean stated likelihood. The yes-band `false_rate` (judged-yes that the lab refuted) is the headline
    gate number. Unknown/None supports fall outside the three bands and are simply not counted here."""
    return {band: _band_stats(band, examples) for band in _BANDS}


def yes_band_false_rate(examples) -> float | None:
    """The headline: of the conclusive yes-band judgments, the fraction the lab REFUTED (over-confidence)."""
    return per_band_calibration(examples)["yes"]["false_rate"]


# --- §77 scorecard metrics (TRAINER_PLAN §5) ------------------------------------------

def _scorable(examples):
    """Conclusive examples that carry a numeric likelihood to score (y=1 confirmed, 0 refuted)."""
    return [(e.clamped_likelihood, 1.0 if e.label_outcome == "confirmed" else 0.0)
            for e in conclusive(examples) if e.clamped_likelihood is not None]


def brier(examples) -> float | None:
    """Mean squared error of the stated likelihood against the lab outcome (0 = perfect, lower is better)."""
    s = _scorable(examples)
    return sum((p - y) ** 2 for p, y in s) / len(s) if s else None


def ece_bins(examples) -> list[dict]:
    """The bins ECE is computed over. NOTE: this ECE is binned by SUPPORT BAND, not by literature-style
    equal-width probability bins — each bin is a support verdict, with its weight, the judge's mean stated
    likelihood, and the observed lab-confirmation rate."""
    conc = [e for e in conclusive(examples) if e.clamped_likelihood is not None and e.support in _BANDS]
    total = len(conc)
    out = []
    for band in _BANDS:
        grp = [e for e in conc if e.support == band]
        if not grp:
            continue
        out.append({"band": band, "n": len(grp), "weight": len(grp) / total,
                    "mean_pred": sum(e.clamped_likelihood for e in grp) / len(grp),
                    "confirmation_rate": sum(1 for e in grp if e.label_outcome == "confirmed") / len(grp)})
    return out


def ece(examples) -> float | None:
    """Expected Calibration Error, band-binned (see `ece_bins`): the support-weighted gap between the judge's
    mean stated likelihood and the observed lab-confirmation rate in each band."""
    bins = ece_bins(examples)
    if not bins:
        return None
    return sum(b["weight"] * abs(b["mean_pred"] - b["confirmation_rate"]) for b in bins)


def false_confirmed_rate(examples) -> float | None:
    """THE GUARDRAIL (TRAINER_PLAN §4): of the judge's confident (yes-band) conclusive calls, the fraction the lab
    refuted. A calibration that makes this rise is a regression, no matter what else improves."""
    return yes_band_false_rate(examples)


def confirmed_recall(examples) -> float | None:
    """Of the clusters the lab CONFIRMED, the fraction the judge had rated support=yes (did we keep catching them)."""
    confirmed = [e for e in examples if e.label_outcome == "confirmed"]
    return sum(1 for e in confirmed if e.support == "yes") / len(confirmed) if confirmed else None


def inconclusive_rate(examples) -> float | None:
    """Of all labeled examples, the fraction the lab could not decide (did we get vaguer)."""
    return sum(1 for e in examples if e.label_outcome == "inconclusive") / len(examples) if examples else None


def scorecard(examples) -> dict:
    """The minimum-viable-trainer: three honest numbers (the false-CONFIRMED guardrail, confirmed-recall, the
    inconclusive rate) plus ECE/Brier and the per-band breakdown. Every number carries the §131 CAVEAT."""
    pb = per_band_calibration(examples)
    for band, st in pb.items():
        grp = [e for e in conclusive(examples) if e.support == band and e.clamped_likelihood is not None]
        st["brier"] = (sum((e.clamped_likelihood - (1.0 if e.label_outcome == "confirmed" else 0.0)) ** 2
                           for e in grp) / len(grp)) if grp else None
        st["calibration_gap"] = (abs(st["mean_likelihood"] - st["confirmation_rate"])
                                 if st["mean_likelihood"] is not None and st["confirmation_rate"] is not None else None)
    return {
        "n_examples": len(examples),
        "n_conclusive": len(conclusive(examples)),
        "false_confirmed_rate": false_confirmed_rate(examples),
        "confirmed_recall": confirmed_recall(examples),
        "inconclusive_rate": inconclusive_rate(examples),
        "ece": ece(examples),
        "ece_method": "band-binned",
        "ece_bins": ece_bins(examples),
        "brier": brier(examples),
        "per_band": pb,
        "caveat": CAVEAT,
    }


def _fmt(x, nd=2) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def format_scorecard(sc: dict) -> str:
    """Render the scorecard as plain ASCII (terminal-safe; no chars that break a cp1252 console)."""
    L = [
        "MINIMUM-VIABLE CALIBRATION SCORECARD   (read-only, measurement-only)",
        f"labeled examples: {sc['n_examples']}   conclusive (confirmed/refuted): {sc['n_conclusive']}",
        "",
        f"  GUARDRAIL  false-CONFIRMED rate (judged-yes, lab refuted): {_fmt(sc['false_confirmed_rate'])}",
        f"             confirmed-recall (lab-confirmed the judge rated yes): {_fmt(sc['confirmed_recall'])}",
        f"             inconclusive rate (lab could not decide): {_fmt(sc['inconclusive_rate'])}",
        f"  calibration error  ECE (band-binned): {_fmt(sc['ece'], 3)}   Brier: {_fmt(sc['brier'], 3)}",
        "",
        "per support band (observed lab-confirmation vs the judge's stated likelihood):",
        f"  {'support':<8}{'n':>4}{'conc':>6}{'confirm':>9}{'[Wilson 95%]':>16}{'mean-lik':>10}{'gap':>7}{'Brier':>8}",
        "  " + "-" * 68,
    ]
    for band in _BANDS:
        st = sc["per_band"][band]
        wil = f"[{_fmt(st['wilson_lo'])},{_fmt(st['wilson_hi'])}]" if st["n_conclusive"] else "[--]"
        L.append(f"  {band:<8}{st['n']:>4}{st['n_conclusive']:>6}{_fmt(st['confirmation_rate']):>9}{wil:>16}"
                 f"{_fmt(st['mean_likelihood']):>10}{_fmt(st['calibration_gap']):>7}{_fmt(st['brier']):>8}")
    L += ["", f"CAVEAT: {sc['caveat']}"]
    return "\n".join(L)


# --- §117 the discovery funnel --------------------------------------------------------

def funnel_from_reports(reports: list[dict]) -> dict:
    """hypotheses (ideator findings) -> ranked (Conference) -> executed (attack pair) -> confirmed (lab).
    The master miss-localizer: each drop-off says where the pipeline shed candidates."""
    findings, conf, attacks = views.split_reports(reports)
    hyp = len(findings)
    ranked = len((conf or {}).get("ranked", []))
    executed = len(attacks)
    confirmed = sum(1 for a in attacks if a.get("outcome") == "confirmed")
    refuted = sum(1 for a in attacks if a.get("outcome") == "refuted")
    inconclusive = sum(1 for a in attacks if a.get("outcome") == "inconclusive")
    return _with_drops({"hypotheses": hyp, "ranked": ranked, "executed": executed, "confirmed": confirmed,
                        "refuted": refuted, "inconclusive": inconclusive})


def _with_drops(f: dict) -> dict:
    # clamp each stage drop at 0: an off-roster attack (more executed than ranked) must read as a monotonic
    # narrowing, never a negative "drop". (The funnel counts all attacks; the scorecard counts only ranked-and-executed.)
    f["drops"] = {"hypotheses->ranked": max(0, f["hypotheses"] - f["ranked"]),
                  "ranked->executed": max(0, f["ranked"] - f["executed"]),
                  "executed->confirmed": max(0, f["executed"] - f["confirmed"])}
    f["caveat"] = CAVEAT
    return f


def funnel_from_run(data_dir, run_id: str) -> dict:
    with ReviewData(data_dir) as rd:
        return funnel_from_reports(rd.reports(run_id))


def funnel_from_store(data_dir) -> dict:
    agg = {k: 0 for k in ("hypotheses", "ranked", "executed", "confirmed", "refuted", "inconclusive")}
    with ReviewData(data_dir) as rd:
        for t in rd.targets():
            for r in rd.runs(t["target"]):
                f = funnel_from_reports(rd.reports(r["run_id"]))
                for k in agg:
                    agg[k] += f[k]
    return _with_drops(agg)


def format_funnel(fn: dict) -> str:
    """Render the funnel as plain ASCII bars (terminal-safe; no chars that break a cp1252 console)."""
    stages = [("hypotheses", fn["hypotheses"]), ("ranked", fn["ranked"]),
              ("executed", fn["executed"]), ("confirmed", fn["confirmed"])]
    top = max(fn["hypotheses"], 1)
    width = 40
    L = ["DISCOVERY FUNNEL   (read-only, measurement-only)",
         "hypotheses -> ranked -> executed -> confirmed; where the pipeline drops candidates", ""]
    for name, count in stages:
        bar = "#" * max(1, round(width * count / top)) if count else ""
        L.append(f"  {name:<11}{count:>4} |{bar}")
    L += ["",
          f"  drop-offs: at Conference -{fn['drops']['hypotheses->ranked']}   "
          f"ranked-but-not-executed -{fn['drops']['ranked->executed']}   "
          f"executed-but-not-confirmed -{fn['drops']['executed->confirmed']} "
          f"(refuted {fn['refuted']}, inconclusive {fn['inconclusive']})",
          "", f"CAVEAT: {fn['caveat']}"]
    return "\n".join(L)
