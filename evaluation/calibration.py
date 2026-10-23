"""
Threshold calibration from labelled comparisons.

genuine  = cosine scores of a query against the reference of the SAME person
impostor = cosine scores of a query against references of OTHER people

A threshold t accepts a pair when score >= t:
  false-match rate (FMR)       = share of impostor scores >= t
  false-non-match rate (FNMR)  = share of genuine scores  <  t
Pure NumPy; no randomness.
"""
import math

import numpy as np

MIN_GENUINE = 30
MIN_IMPOSTOR = 100


def _up(x, places=3):
    """Round UP so the reported threshold never admits more impostors than measured."""
    f = 10 ** places
    return math.ceil(x * f - 1e-9) / f


def fmr(impostor, t):
    imp = np.asarray(impostor, float)
    return float(np.mean(imp >= t)) if imp.size else 0.0


def fnmr(genuine, t):
    gen = np.asarray(genuine, float)
    return float(np.mean(gen < t)) if gen.size else 0.0


def threshold_at_fmr(impostor, target):
    """Smallest threshold whose false-match rate on the impostor scores is <= target."""
    imp = np.sort(np.asarray(impostor, float))
    if not imp.size:
        return None
    for t in np.unique(np.concatenate([imp, [imp[-1] + 1e-6]])):
        if np.mean(imp >= t) <= target:
            return _up(float(t))
    return _up(float(imp[-1]) + 1e-6)


def eer_threshold(genuine, impostor):
    """Threshold where FMR and FNMR are closest, and the (approximate) equal error rate."""
    gen, imp = np.asarray(genuine, float), np.asarray(impostor, float)
    if not gen.size or not imp.size:
        return None, None
    best_t, best_gap, best_eer = None, 2.0, None
    for t in np.unique(np.concatenate([gen, imp])):
        a, b = fmr(imp, t), fnmr(gen, t)
        if abs(a - b) < best_gap - 1e-12:
            best_t, best_gap, best_eer = float(t), abs(a - b), (a + b) / 2
    return round(best_t, 4), round(best_eer, 4)


def summarize(genuine, impostor):
    """Distribution summary + suggested thresholds for the Evaluation page."""
    gen, imp = np.asarray(genuine, float), np.asarray(impostor, float)

    def r(x):
        return None if x is None else round(float(x), 4)
    out = {
        'genuine_n': int(gen.size), 'impostor_n': int(imp.size),
        'genuine_mean': r(gen.mean()) if gen.size else None, 'genuine_median': r(np.median(gen)) if gen.size else None,
        'genuine_min': r(gen.min()) if gen.size else None,
        'impostor_mean': r(imp.mean()) if imp.size else None, 'impostor_max': r(imp.max()) if imp.size else None,
        'impostor_p95': r(np.percentile(imp, 95)) if imp.size else None,
        'impostor_p99': r(np.percentile(imp, 99)) if imp.size else None,
    }
    for label, target in (('fmr_1', 0.01), ('fmr_5', 0.05)):
        t = threshold_at_fmr(imp, target)
        out['thr_' + label] = t
        out['kept_' + label] = r((1 - fnmr(gen, t)) * 100) if t is not None and gen.size else None   # % genuine accepted
    out['eer_threshold'], out['eer'] = eer_threshold(gen, imp)
    out['reliable'] = bool(gen.size >= MIN_GENUINE and imp.size >= MIN_IMPOSTOR)
    return out
