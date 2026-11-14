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
from __future__ import annotations

import math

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
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    margin = (z / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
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
