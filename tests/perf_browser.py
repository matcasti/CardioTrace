#!/usr/bin/env python3
"""
CardioTrace performance tests in headless Chromium (same set-up as run_tests.py: local copies of the libraries and a
simulated Polar H10).

  python perf_browser.py               # exit code 0 = every budget met
  python perf_browser.py --report      # print the timings only, never fail

Two kinds of checks:
  * structural ones, independent of the machine: page weight, which Plotly bundle is loaded, how many chart redraws
    start-up costs, and that listing sessions / auto-saving never reads or rewrites the stored ECG;
  * timings with generous budgets (several times what a 2024 laptop needs) for start-up, the five tabs with a
    realistic history (40 sessions of 30 min with ECG), opening a session, auto-save and live updates of a
    2-hour recording.
"""
import gzip, json, os, re, statistics, sys
from playwright.sync_api import sync_playwright
import run_tests as rt

REPORT_ONLY = '--report' in sys.argv
RESULTS = []

def budget(name, value, limit, unit='ms'):
    ok = value <= limit
    RESULTS.append(ok or REPORT_ONLY)
    print(f"  {'PASS' if ok or REPORT_ONLY else 'FAIL'} {name}: {value:.1f} {unit} (budget {limit} {unit})")

def check(cond, msg):
    RESULTS.append(bool(cond)); print(('  PASS ' if cond else '  FAIL ') + msg)

def med(xs): return statistics.median(xs)

FRAME = "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
TIMED = """async (expr) => { const t0 = performance.now(); await (0, eval)(expr);
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return performance.now() - t0; }"""
SEED_STORED = """async (o) => {
  for (let s = 0; s < o.count; s++) {
    const n = Math.round(o.minutes * 60 / 0.85), rr = [], ts = []; let t = 0;
    for (let i = 0; i < n; i++) { const r = 850 + 40*Math.sin(2*Math.PI*0.1*t) + 25*Math.sin(2*Math.PI*0.25*t) + (Math.random()-0.5)*20; rr.push(r); ts.push(t); t += r/1000; }
    const m = Math.round(t * 130), et = new Float64Array(m), ev = new Int32Array(m);
    for (let i = 0; i < m; i++) { et[i] = i / 130; ev[i] = (Math.sin(i / 7) * 800) | 0; }
    await saveSession({ startTime: Date.parse('2026-01-02T10:00:00Z') + s*86400000, filename: 'S' + s, rrIntervals: rr, timestamps: ts,
       rawRRIntervals: rr, rawTimestamps: ts, rawArrivals: ts, eventMarkers: [], annotations: [], tags: ['t' + (s % 5)],
       avgRR: 850, rmssd: 30, sri: 0, sriComponents: {rmssd:0,lfhf:0,hrRecovery:0}, peakHR: 80, ecg: { fs: 130, t: et, v: ev }, duration: Math.round(t) });
  }
}"""
# Counts IndexedDB reads of whole session records (get / getAll / cursors on the 'sessions' store)
SPY_IDB = """(() => { window.__idb = { sessionsGetAll: 0, ecgPuts: 0 };
  const P = IDBObjectStore.prototype, ga = P.getAll, put = P.put;
  P.getAll = function (...a) { if (this.name === 'sessions') window.__idb.sessionsGetAll++; return ga.apply(this, a); };
  P.put = function (...a) { if (this.name === 'ecg') window.__idb.ecgPuts++; return put.apply(this, a); }; })()"""

def page_weight():
    print('\nPage weight (gzip, what a first visit downloads)')
    html = open(os.path.join(rt.ROOT, 'index.html'), encoding='utf-8').read()
    check('plotly-cartesian-2.27.0.min.js' in html and 'plotly-2.27.0.min.js' not in html, 'index.html loads the Plotly cartesian bundle, not the full one')
    check(not re.search(r'<script[^>]+jszip', html), 'JSZip is not on the start-up path (loaded when idle / on demand)')
    files = [os.path.join(rt.ROOT, f) for f in ('index.html', 'style.css', 'engine.js')] + \
            [rt.LIBS[k] for k in ('plotly', 'gridstack-all.js', 'gridstack.min.css')]
    kb = sum(len(gzip.compress(open(f, 'rb').read(), 6)) for f in files) / 1024
    budget('start-up download (HTML, CSS, JS and libraries)', kb, 650, 'KB')

def startup(b, base):
    print('\nStart-up')
    a = rt.App(b, base); p = a.p
    p.add_init_script("""(() => { const o = console.log; console.log = function (...x) { if (String(x[0]).includes('App initialized')) window.__initT = performance.now(); return o.apply(this, x); };
        window.__plotly = 0; const iv = setInterval(() => { if (!window.Plotly || Plotly.__spied) return; Plotly.__spied = 1; clearInterval(iv);
          for (const k of ['newPlot', 'react', 'update', 'relayout', 'restyle']) { const f = Plotly[k]; Plotly[k] = function (...y) { window.__plotly++; return f.apply(this, y); }; } }, 0); })()""")
    a.open(1500)
    times = []
    for _ in range(3):
        p.reload(); p.wait_for_function('window.__initT', timeout=30000); p.wait_for_timeout(300)
        times.append(p.evaluate('window.__initT'))
    budget('page ready (engine initialised)', med(times), 1500)
    budget('Plotly redraws during start-up (7 plots)', p.evaluate('window.__plotly'), 30, 'calls')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

def history_views(b, base):
    print('\nHistory of 40 sessions (30 min each, with ECG)')
    a = rt.App(b, base); p = a.open(1500)
    p.evaluate(SEED_STORED, {'count': 40, 'minutes': 30})
    p.reload(); p.wait_for_timeout(1500); p.evaluate(SPY_IDB)
    n = p.evaluate("loadSessions().then(s => ({n: s.length, inlineECG: s.filter(x => x.ecg).length, info: s.filter(x => x.ecgInfo && x.ecgInfo.n > 0).length}))")
    check(n['n'] == 40 and n['inlineECG'] == 0 and n['info'] == 40, f'session lists carry no ECG, only its size {n}')
    p.evaluate("window.__idb.sessionsGetAll = 0")
    budget('History badge refresh (runs after every auto-save)', med([p.evaluate(TIMED, 'updateHistoryBadge()') for _ in range(5)]), 150)
    check(p.evaluate("window.__idb.sessionsGetAll") == 0, 'the History badge reads no session record')
    for tab, fn in [('history', 'renderHistory'), ('analyze', 'renderAnalyzeTab'), ('export', 'renderExportTab'), ('subjects', 'renderSubjects')]:
        js = f"(async () => {{ document.querySelector('.tab-btn[data-tab=\"{tab}\"]').click(); await {fn}(); }})()"
        p.evaluate(TIMED, js)   # warm-up (fills the metric caches)
        budget(f'{tab.capitalize()} tab', med([p.evaluate(TIMED, js) for _ in range(3)]), 400)
    sid = p.evaluate("loadSessions().then(s => s[0].id)")
    budget('open a stored session (with its ECG)', med([p.evaluate(TIMED, f'restoreSession({sid})') for _ in range(3)]), 600)
    check(p.evaluate("sessionECG && sessionECG.v.length > 200000"), 'the opened session has its ECG')
    heap = p.evaluate("performance.memory ? performance.memory.usedJSHeapSize / 1e6 : 0")
    budget('JavaScript memory after browsing every tab', heap, 300, 'MB')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

def live_recording(b, base):
    print('\nLive recording (2 hours in memory, with ECG)')
    a = rt.App(b, base, settings={'calibrationSecs': 1, 'autosaveSecs': 120}); p = a.open(1500); a.connect(1800)
    p.evaluate(f"""(() => {{ const T = ({rt.SEED_RR})(8470); rawArrivals = rawTimestamps.slice(); calibrationStartTime = Date.now() - T * 1000;
        const m = Math.round(T * 130); for (let i = 0; i < m; i++) {{ ecgAllT.push(i / 130); ecgAllV.push((Math.sin(i / 7) * 800) | 0); }} }})()""")
    worst = []
    for _ in range(9):
        worst.append(p.evaluate("""async () => { Object.keys(chartUpdateThrottle).forEach(k => chartUpdateThrottle[k] = 0); _cwtLastUpdate = 0;
            await new Promise(r => requestAnimationFrame(r)); const t0 = performance.now(); __ble.hr([850], 70); return performance.now() - t0; }"""))
    budget('one heart-rate notification redrawing all 7 plots', med(worst), 150)
    p.evaluate(SPY_IDB)
    first = p.evaluate(TIMED, 'autoSaveSession()')
    puts_first = p.evaluate("window.__idb.ecgPuts")
    p.evaluate("(() => { const n = ecgAllT.length; for (let i = 0; i < 2600; i++) { ecgAllT.push((n + i) / 130); ecgAllV.push(0); } window.__idb.ecgPuts = 0; })()")
    nxt = med([p.evaluate(TIMED, 'autoSaveSession()') for _ in range(3)])
    check(puts_first >= 14 and p.evaluate("window.__idb.ecgPuts") <= 3, f'later auto-saves rewrite only the newest ECG block ({puts_first} blocks the first time, then {p.evaluate("window.__idb.ecgPuts")} over 3 saves)')
    budget('auto-save of a 2-hour recording with ECG (first)', first, 600)
    budget('auto-save of a 2-hour recording with ECG (next ones)', nxt, 150)
    stored = p.evaluate("loadSession(currentSessionId).then(s => s.ecg.v.length) ")
    check(stored == p.evaluate("ecgAllV.length"), f'the stored ECG is complete after incremental saves ({stored} samples)')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

if __name__ == '__main__':
    if not os.path.isdir(rt.NM): sys.exit('Run `npm install` inside tests/ first.')
    srv, base = rt.serve()
    page_weight()
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--enable-precise-memory-info'])
        for fn in (startup, history_views, live_recording):
            try: fn(b, base)
            except Exception as e:
                import traceback; traceback.print_exc(); RESULTS.append(False); print(f'  FAIL (exception in {fn.__name__})')
        b.close()
    passed = sum(RESULTS)
    print(f'\n{passed}/{len(RESULTS)} performance checks passed')
    sys.exit(0 if passed == len(RESULTS) else 1)
