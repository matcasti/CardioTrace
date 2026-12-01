"""
Sensitivity of the clean series to the artifact settings (reviewer request, revision round 1).

  python verification/artifact_sensitivity.py     (from the repository root; needs playwright + tests/node_modules)

The application's own correction function (applyArtifactCorrection, loaded from engine.js in a browser page) is
applied with the three live thresholds (maximum difference from the preceding accepted interval of 150, 300 and
500 ms), with the 20 % relative rule and the running-median rule (artifacts removed), and with the automatic method
of Lipponen and Tarvainen (2019, artifacts corrected).
For each setting we report the share of intervals rejected (or corrected) and the error of RMSSD and SDNN with
respect to the artifact-free truth:
  real        the 983-interval two-strap recording (manuscript/raw_data), truth = the recording itself
  rest+1%     5-min synthetic resting series (850 ms, respiratory and Mayer waves) with 1 % of beats replaced by
              artifacts (ectopic short-long pairs, missed beats = two intervals merged, extra beats = one split)
  rest+3%     same with 3 % artifacts
  slowbreath  artifact-free paced breathing at 0.1 Hz with very large respiratory sinus arrhythmia (1000 ms mean,
              ±250 ms), where genuine successive differences reach ~160 ms
Synthetic conditions use 20 random seeds; values are mean (minimum–maximum) over seeds.
Results: printed table and verification/artifact_sensitivity.json.
"""
import json, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import run_tests as T
from playwright.sync_api import sync_playwright

SETTINGS = [('Δ ≤ 150 ms', {'method': 'delta', 'deltaMs': 150, 'correction': 'remove'}),
            ('Δ ≤ 300 ms (default)', {'method': 'delta', 'deltaMs': 300, 'correction': 'remove'}),
            ('Δ ≤ 500 ms', {'method': 'delta', 'deltaMs': 500, 'correction': 'remove'}),
            ('Δ ≤ 20 % (Malik)', {'method': 'percent', 'percent': 20, 'correction': 'remove'}),
            ('Running median, medium (25 %)', {'method': 'median', 'level': 'medium', 'correction': 'remove'}),
            ('Automatic (Lipponen & Tarvainen)', {'method': 'lipponen', 'correction': 'interpolate', 'iterative': True})]

def rmssd(rr): d = np.diff(rr); return float(np.sqrt(np.mean(d ** 2)))
def sdnn(rr): return float(np.std(rr, ddof=1))

def rest(seed, dur=300.0):
    rng = np.random.default_rng(seed); t, out = 0.0, []
    while t < dur:
        v = 850 + 35 * np.sin(2 * np.pi * 0.25 * t) + 25 * np.sin(2 * np.pi * 0.1 * t) + rng.normal(0, 8)
        out.append(float(v)); t += v / 1000
    return np.array(out)

def slow_breathing(seed, dur=300.0):
    rng = np.random.default_rng(seed); t, out = 0.0, []
    while t < dur:
        v = 1000 + 250 * np.sin(2 * np.pi * 0.1 * t) + rng.normal(0, 8)
        out.append(float(v)); t += v / 1000
    return np.array(out)

def inject(rr, share, seed):
    """Replace ~share of the beats by artifacts (ectopic pair, missed beat, extra beat), in equal numbers."""
    rng = np.random.default_rng(10_000 + seed); rr = list(rr)
    k_n = max(1, int(round(share * len(rr))))
    spots = sorted(rng.choice(np.arange(10, len(rr) - 10), k_n, replace=False), reverse=True)
    for j, k in enumerate(spots):
        kind = j % 3
        if kind == 0:   a = rr[k] * 0.65; rr[k + 1] += rr[k] - a; rr[k] = a          # premature beat + compensatory pause
        elif kind == 1: rr[k] = rr[k] + rr[k + 1]; del rr[k + 1]                      # missed beat
        else:           a = rr[k] * 0.45; rr.insert(k + 1, rr[k] - a); rr[k] = a      # extra (spurious) beat
    return np.array(rr)

def main():
    real = np.array([float(x) for x in open(os.path.join(ROOT, 'manuscript', 'raw_data', 'cardiotrace.txt')).read().split()])[13:13 + 983]
    conditions = {'real': [(real, real)]}
    conditions['rest+1%'] = [(inject(rest(s), 0.01, s), rest(s)) for s in range(20)]
    conditions['rest+3%'] = [(inject(rest(s), 0.03, s), rest(s)) for s in range(20)]
    conditions['slowbreath'] = [(slow_breathing(s), slow_breathing(s)) for s in range(20)]
    srv, base = T.serve()
    table = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(); a = T.App(b, base); p = a.open()
        for cond, series in conditions.items():
            for label, cfg in SETTINGS:
                rej, e_rmssd, e_sdnn = [], [], []
                for raw, truth in series:
                    times = list(np.cumsum(raw) / 1000)
                    res = p.evaluate("(a)=>applyArtifactCorrection(a[0], a[1], a[2])", [list(map(float, raw)), times, cfg])
                    clean = np.array(res['rr'])
                    rej.append(100 * len(res['flagged']) / len(raw))
                    e_rmssd.append(100 * (rmssd(clean) - rmssd(truth)) / rmssd(truth))
                    e_sdnn.append(100 * (sdnn(clean) - sdnn(truth)) / sdnn(truth))
                f = lambda v: {'mean': float(np.mean(v)), 'min': float(np.min(v)), 'max': float(np.max(v))}
                table.append({'condition': cond, 'setting': label, 'n_series': len(series),
                              'flagged_pct': f(rej), 'rmssd_error_pct': f(e_rmssd), 'sdnn_error_pct': f(e_sdnn)})
        a.close(); b.close()
    fmt = lambda d: f"{d['mean']:7.1f} ({d['min']:.1f} to {d['max']:.1f})" if d['min'] != d['max'] else f"{d['mean']:7.1f}"
    print(f"{'condition':11s} {'setting':34s} {'flagged %':>24s} {'RMSSD error %':>26s} {'SDNN error %':>24s}")
    for r in table:
        print(f"{r['condition']:11s} {r['setting']:34s} {fmt(r['flagged_pct']):>24s} {fmt(r['rmssd_error_pct']):>26s} {fmt(r['sdnn_error_pct']):>24s}")
    json.dump(table, open(os.path.join(ROOT, 'verification', 'artifact_sensitivity.json'), 'w'), indent=1)

if __name__ == '__main__':
    main()
