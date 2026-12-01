"""
Controlled test of beat and event-marker timing (reviewer request, revision round 1).

  python verification/timing_simulation.py     (from the repository root; needs playwright + tests/node_modules)

Ground truth: RR series with known beat times T_k (rest, exertion and recovery phases) and experimenter events at
known times E on the host clock. The Polar H10 sends one Heart Rate notification about every second carrying the
RR intervals of the beats completed since the previous notification; each notification reaches the browser after a
latency L. Three delivery scenarios are simulated:
  nominal  L ~ U(20, 80) ms
  jitter   L = 20 ms + exponential (mean 150 ms), capped at 1 s
  bursty   as nominal, but 10 % of notifications are held for 1-3 s (link congestion) and released in order
  lossy    as nominal, but 2 % of notifications never arrive (their intervals are missing from the record)
Three time-stamping rules are compared, all run with CardioTrace's own functions in a browser page:
  previous   every interval of a notification receives the notification's arrival time (submitted version)
  live       within a notification, earlier beats are dated by subtracting the following intervals (packetBeatTimes)
  stored     envelope alignment of the cumulative-RR timeline to the arrival times (refineBeatTimes), applied on
             every auto-save and export Event markers are stamped from the host clock when the key is pressed, so their
alignment error with respect to the RR series equals the error of the beat time stamps.
Part B repeats the nominal scenario end to end through the real Bluetooth handler (handleHRData) and the Mark Event
action (addEventMarker), with the browser clock driven by the simulation.
Results: printed tables and verification/timing_results.json.
"""
import json, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import run_tests as T                                     # local server + simulated Polar H10
from playwright.sync_api import sync_playwright

def truth_rr(seed):
    """RR series (ms): 5 min rest (850 ms), 2 min exertion (520 ms), 5 min recovery (ramp 560 -> 800 ms)."""
    rng = np.random.default_rng(seed); t = 0.0; rr = []
    while t < 720:
        base = 850 if t < 300 else 520 if t < 420 else 560 + 240 * min(1.0, (t - 420) / 180)
        amp = 40 if t < 300 else 8 if t < 420 else 20
        v = base + amp * np.sin(2 * np.pi * 0.25 * t) + 15 * np.sin(2 * np.pi * 0.1 * t) + rng.normal(0, 6)
        rr.append(float(v)); t += v / 1000
    return np.array(rr)

def notifications(T_beats, rng, scenario):
    """[(arrival_s, [indices of beats in the packet])] — one packet per ~1 s, beats completed since the last one."""
    out, k, n = [], 0, len(T_beats)
    send = rng.uniform(0, 1.0)
    released = 0.0
    while k < n:
        idx = []
        while k < n and T_beats[k] <= send: idx.append(k); k += 1
        if scenario in ('nominal', 'lossy'): L = rng.uniform(0.020, 0.080)
        elif scenario == 'jitter': L = min(1.0, 0.020 + rng.exponential(0.150))
        else: L = rng.uniform(0.020, 0.080) + (rng.uniform(1.0, 3.0) if rng.random() < 0.10 else 0.0)
        arrival = max(send + L, released)                  # BLE delivers notifications in order
        released = arrival
        if idx and not (scenario == 'lossy' and rng.random() < 0.02): out.append((arrival, idx))
        send += rng.uniform(0.95, 1.05)                    # device reporting interval ~1 s
    return out

def summarize(err):
    a = np.abs(np.asarray(err)) * 1000
    return {'median_ms': float(np.median(a)), 'p95_ms': float(np.percentile(a, 95)), 'max_ms': float(a.max())}

def wrong_side(T_beats, stamps, events):
    """Beats whose time stamp falls on the other side of an event than the true beat time."""
    T_beats, stamps = np.asarray(T_beats), np.asarray(stamps)
    per_event = [int(np.sum((T_beats < e) != (stamps < e))) for e in events]
    return {'events_with_misassigned_beats_pct': 100 * float(np.mean(np.array(per_event) > 0)),
            'max_misassigned_beats_per_event': int(max(per_event))}

def main():
    srv, base = T.serve()
    results = {'A': {}, 'B': {}}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        a = T.App(b, base); p = a.open()
        # ── Part A: time-stamping rule on many simulated recordings ─────────────────────────────
        for scenario in ('nominal', 'jitter', 'bursty', 'lossy'):
            err_new, err_old, err_ref, ws_new, ws_old, ws_ref = [], [], [], [], [], []
            for seed in range(20):
                rng = np.random.default_rng(1000 + seed)
                rr = truth_rr(seed); T_all = np.cumsum(rr) / 1000
                pk = notifications(T_all, rng, scenario)
                T_beats = np.array([T_all[i] for _, idx in pk for i in idx])        # beats actually received
                stamps_new = p.evaluate("""(pk)=>{ const out=[]; let prev=0;
                    for (const [arr, rr] of pk) { const t=packetBeatTimes(rr, arr, prev); out.push(...t); prev=t[t.length-1]; } return out; }""",
                    [[arr, [float(rr[i]) for i in idx]] for arr, idx in pk])
                stamps_old = [arr for arr, idx in pk for _ in idx]
                stamps_ref = p.evaluate("(a)=>refineBeatTimes(a[0], a[1])", [[float(rr[i]) for _, idx in pk for i in idx], [arr for arr, idx in pk for _ in idx]])
                events = rng.uniform(20, T_beats[-1] - 20, 30)
                err_new.extend(np.array(stamps_new) - T_beats); err_old.extend(np.array(stamps_old) - T_beats); err_ref.extend(np.array(stamps_ref) - T_beats)
                ws_new.append(wrong_side(T_beats, stamps_new, events)); ws_old.append(wrong_side(T_beats, stamps_old, events)); ws_ref.append(wrong_side(T_beats, stamps_ref, events))
            agg = lambda ws: {'events_with_misassigned_beats_pct': float(np.mean([w['events_with_misassigned_beats_pct'] for w in ws])),
                              'max_misassigned_beats_per_event': int(max(w['max_misassigned_beats_per_event'] for w in ws))}
            results['A'][scenario] = {'beats': len(err_new), 'events': 30 * 20,
                                      'stored': {**summarize(err_ref), **agg(ws_ref)},
                                      'live': {**summarize(err_new), **agg(ws_new)},
                                      'previous': {**summarize(err_old), **agg(ws_old)}}
        # ── Part B: end to end through handleHRData and addEventMarker, nominal scenario ─────────
        a.connect(1800)
        rng = np.random.default_rng(7); rr = truth_rr(7)[:400]; T_beats = np.cumsum(rr) / 1000
        pk = notifications(T_beats, rng, 'nominal')
        events = sorted(rng.uniform(10, T_beats[-1] - 10, 20))
        T0 = 1.0e9                                             # host-clock origin (ms); calibration ends at T0
        p.evaluate("""(T0)=>{ window.__now = T0; Date.now = () => window.__now;
            rrIntervals=[];timestamps=[];rawRRIntervals=[];rawTimestamps=[];eventMarkers=[];sessionAnnotations=[];
            calibrationStartTime = T0; isCalibrating = false; sessionArtifactCfg = {method:'delta',deltaMs:500,correction:'remove'}; }""", T0)
        ev = list(events); stamped_events = []
        for arr, idx in pk:
            while ev and ev[0] <= arr:
                e = ev.pop(0); p.evaluate(f"window.__now = {T0 + e * 1000}; addEventMarker()"); stamped_events.append(e)
            p.evaluate(f"window.__now = {T0 + arr * 1000}"); p.evaluate("(rr)=>__ble.hr(rr, 70)", [float(rr[i]) for i in idx])
        p.evaluate("refineLiveTimestamps()")                    # what every auto-save / export applies
        got = p.evaluate("({t: rawTimestamps, ev: eventMarkers.map(e=>e.time)})")
        e2e = np.array(got['t']) - T_beats[:len(got['t'])]
        ev_err = np.array(got['ev']) - np.array(stamped_events)
        results['B'] = {'beats': len(got['t']), 'events': len(got['ev']), **summarize(e2e),
                        'event_marker_error_max_ms': float(np.abs(ev_err).max() * 1000),
                        **wrong_side(T_beats[:len(got['t'])], got['t'], stamped_events)}
        a.close(); b.close()
    print('PART A - time stamps vs true beat times (20 recordings x 12 min per scenario, 30 events each)')
    for sc, r in results['A'].items():
        for rule in ('stored', 'live', 'previous'):
            x = r[rule]
            print(f"  {sc:8s} {rule:14s} median {x['median_ms']:7.1f} ms  p95 {x['p95_ms']:7.1f} ms  max {x['max_ms']:7.1f} ms  "
                  f"events with a misassigned beat {x['events_with_misassigned_beats_pct']:5.1f} %  (max {x['max_misassigned_beats_per_event']} beats)")
    x = results['B']
    print(f"PART B - end to end through the Bluetooth handler + auto-save refinement (nominal): {x['beats']} beats, median {x['median_ms']:.1f} ms, p95 {x['p95_ms']:.1f} ms, max {x['max_ms']:.1f} ms; "
          f"event markers off by at most {x['event_marker_error_max_ms']:.3f} ms; events with a misassigned beat {x['events_with_misassigned_beats_pct']:.1f} %")
    json.dump(results, open(os.path.join(ROOT, 'verification', 'timing_results.json'), 'w'), indent=1)

if __name__ == '__main__':
    main()
