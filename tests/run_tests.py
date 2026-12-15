#!/usr/bin/env python3
"""
CardioTrace automated browser tests (headless Chromium + simulated Polar H10).

  cd tests && npm install            # test-only copies of Plotly, GridStack and JSZip (versions pinned as in index.html)
  pip install playwright && playwright install chromium
  python run_tests.py                # exit code 0 = all checks passed

The app is served from the repository root; the three CDN libraries are answered from tests/node_modules,
and navigator.bluetooth is replaced by a mock device that exposes the Heart Rate, Battery and PMD
characteristics and lets the tests inject Heart Rate and ECG notifications, or drop the link.
"""
import functools, http.server, json, os, socketserver, sys, tempfile, threading, zipfile, traceback
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
NM = os.path.join(HERE, 'node_modules')
LIBS = {'plotly': f'{NM}/plotly.js-cartesian-dist-min/plotly-cartesian.min.js', 'jszip': f'{NM}/jszip/dist/jszip.min.js',
        'gridstack-all.js': f'{NM}/gridstack/dist/gridstack-all.js', 'gridstack.min.css': f'{NM}/gridstack/dist/gridstack.min.css'}

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
def serve():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'

MOCK_BLE = r"""
(() => {
  const chars = {};
  const mk = u => { const c = new EventTarget(); c.uuid = u; c.value = null; c.writes = [];
    c.startNotifications = async () => c; c.readValue = async () => new DataView(new Uint8Array([87]).buffer);
    c.writeValueWithResponse = async v => { c.writes.push(Array.from(v)); };
    c.writeValueWithoutResponse = c.writeValueWithResponse;
    c.writeValue = async () => { throw new Error('deprecated writeValue() must not be used'); }; return c; };
  const get = u => chars[u] || (chars[u] = mk(u));
  const server = { getPrimaryService: async () => ({ getCharacteristic: async u => get(u) }) };
  const device = new EventTarget();
  device.gatt = { connected: false, connect: async () => { device.gatt.connected = true; return server; },
    disconnect: () => { if (!device.gatt.connected) return; device.gatt.connected = false; setTimeout(() => device.dispatchEvent(new Event('gattserverdisconnected')), 0); } };
  Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice: async () => device }, configurable: true });
  const fire = (c, bytes) => { c.value = new DataView(new Uint8Array(bytes).buffer); c.dispatchEvent(new Event('characteristicvaluechanged')); };
  window.__chars = chars;
  window.__ble = {
    hr(rrMs, hr = 70) { const b = [0x10, hr]; for (const ms of rrMs) { const u = Math.round(ms / 1000 * 1024); b.push(u & 255, u >> 8); } fire(get('00002a37-0000-1000-8000-00805f9b34fb'), b); },
    ecg(n = 73, start = 0) { const b = new Array(10).fill(0); for (let i = 0; i < n; i++) { const v = start + i; b.push(v & 255, (v >> 8) & 255, (v >> 16) & 255); } fire(get('fb005c82-02e7-f387-1cad-8acd2d8df0c8'), b); },
    drop() { device.gatt.connected = false; device.dispatchEvent(new Event('gattserverdisconnected')); }
  };
})();
"""
SEED_RR = """(n) => { rrIntervals=[];timestamps=[];rawRRIntervals=[];rawTimestamps=[]; let t=0;
  for (let i=0;i<n;i++){ const r=850+40*Math.sin(2*Math.PI*0.1*t)+25*Math.sin(2*Math.PI*0.25*t)+(Math.random()-0.5)*20;
    rrIntervals.push(r);timestamps.push(t);rawRRIntervals.push(r);rawTimestamps.push(t); t+=r/1000; } return t; }"""
SESSION = """async(o)=>{ const ts=[],rr=[]; for(let i=0;i<o.n;i++){ts.push(i+1);rr.push(800);}
  return await saveSession({startTime:Date.parse('2026-01-02T10:00:00Z'),filename:o.name,rrIntervals:rr,timestamps:ts,rawRRIntervals:rr,rawTimestamps:ts,
  eventMarkers:o.events||[],annotations:[],tags:o.tags||[],avgRR:800,rmssd:0,sri:0,sriComponents:{rmssd:0,lfhf:0,hrRecovery:0},peakHR:75}); }"""
DB_COUNT = "new Promise(res=>{const r=indexedDB.open('PolarH10Monitor');r.onsuccess=()=>{const t=r.result.transaction('sessions').objectStore('sessions').count();t.onsuccess=()=>res(t.result)}})"

class App:
    """One isolated browser context per test."""
    def __init__(self, browser, base, w=1280, h=900, settings=None, cite=False):
        self.ctx = browser.new_context(viewport={'width': w, 'height': h}, accept_downloads=True)
        self.base = base; self.dialogs = []; self.errors = []
        self.ctx.route('**/*', self._route)
        self.p = self.ctx.new_page(); p = self.p
        p.on('pageerror', lambda e: self.errors.append(str(e)))
        p.on('console', lambda m: self.errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        p.on('dialog', lambda d: (self.dialogs.append(d.message), d.accept()))
        p.add_init_script(MOCK_BLE)
        s = json.dumps({'calibrationSecs': 1, 'autosaveSecs': 10, **(settings or {})})
        p.add_init_script(f"if(!localStorage.getItem('cardioTraceSettings')) localStorage.setItem('cardioTraceSettings', '{s}');")
        # The "How to cite" message opens at start-up and would cover the page; only the tests about it (cite=True) see it
        if not cite: p.add_init_script("localStorage.setItem('cardioTraceCiteHidden', '1');")
    def _route(self, r):
        u = r.request.url
        if u.startswith(self.base): return r.continue_()
        for k, path in LIBS.items():
            if k in u: return r.fulfill(path=path, content_type='text/css' if path.endswith('.css') else 'application/javascript',
                                        headers={'Access-Control-Allow-Origin': '*'})   # needed by the Subresource Integrity check
        return r.abort()
    def open(self, wait=1000):
        self.p.goto(self.base + '/index.html'); self.p.wait_for_timeout(wait); return self.p
    def connect(self, wait=1600):
        self.p.click('#connectBtn'); self.p.wait_for_timeout(wait)
    def close(self): self.ctx.close()

RESULTS = []
def check(cond, msg):
    RESULTS.append((bool(cond), msg)); print(('  PASS ' if cond else '  FAIL ') + msg)
    return bool(cond)
TESTS = []
def test(fn): TESTS.append(fn); return fn

# ───────────────────────────── BLE / acquisition ─────────────────────────────
@test
def ble_connect_and_ecg_start(b, base):
    "Connect, calibrate, start ECG through writeValueWithResponse"
    a = App(b, base); p = a.open(); a.connect(2200)
    w = p.evaluate("__chars['fb005c81-02e7-f387-1cad-8acd2d8df0c8'].writes")
    check(p.inner_text('#status').strip().upper() == 'CONNECTED', 'status CONNECTED after calibration')
    check(w and w[0] == [1, 0] and w[1][:2] == [2, 0], f'PMD control writes use writeValueWithResponse: {w}')
    check(not a.errors, f'no page errors {a.errors[:1]}'); a.close()

@test
def ble_disconnect_confirm_and_link_loss(b, base):
    "Disconnect asks for confirmation; a dropped link saves the session"
    a = App(b, base); p = a.open(); a.connect()
    p.click('#disconnectBtn'); p.wait_for_timeout(400)
    check(any('isconnect' in m for m in a.dialogs), 'Disconnect button asks for confirmation'); a.close()
    a = App(b, base); p = a.open(); a.connect()
    for i in range(12): p.evaluate("__ble.hr([800+Math.round(Math.random()*60)],70)"); p.wait_for_timeout(30)
    p.evaluate("__ble.drop()"); p.wait_for_timeout(1200)
    check('SESSION SAVED' in p.inner_text('#status').upper(), 'link loss reported as saved')
    check(p.evaluate(DB_COUNT) == 1, 'exactly one session stored after link loss'); a.close()

@test
def ble_ecg_clock_under_bursts(b, base):
    "ECG timestamps stay monotonic and unscrambled under bursty BLE delivery"
    a = App(b, base); p = a.open(); a.connect(1500)
    p.evaluate("""(()=>{let idx=0,k=0; window.__stop=false; const gaps=[150,973,300,823,100,1023,561,561];
        const tick=()=>{ if(window.__stop) return; __ble.ecg(73,idx); idx+=73; setTimeout(tick,gaps[k++%gaps.length]); }; tick();})()""")
    p.wait_for_timeout(9000); p.evaluate("window.__stop=true")
    d = p.evaluate("(()=>{const g=document.getElementById('ecgChart').data[0];return {x:g.x,y:g.y}})()")
    dts = [d['x'][i+1]-d['x'][i] for i in range(len(d['x'])-1)]
    check(all(t > 0 for t in dts), 'timestamps strictly increasing')
    check(all(d['y'][i] < d['y'][i+1] for i in range(len(d['y'])-1)), 'sample order preserved (ramp input stays a ramp)')
    check(max(dts) < 0.01 and min(dts) > 0.007, f'constant 130 Hz spacing ({min(dts)*1000:.2f}-{max(dts)*1000:.2f} ms)'); a.close()

@test
def ble_reset_and_reconnect_during_calibration(b, base):
    "Reset during calibration, and quick reconnect, do not corrupt calibration"
    a = App(b, base, settings={'calibrationSecs': 4}); p = a.open(800)
    p.click('#connectBtn'); p.wait_for_timeout(1200); p.evaluate("resetSession()"); p.wait_for_timeout(300)
    check(p.evaluate("isCalibrating && calibrationStartTime===null"), 'calibration untouched by reset')
    p.evaluate("__ble.hr([800],70)"); check(p.evaluate("rawRRIntervals.length") == 0, 'no beats recorded during calibration'); a.close()
    a = App(b, base, settings={'calibrationSecs': 5}); p = a.open(800)
    p.click('#connectBtn'); p.wait_for_timeout(1500); p.click('#disconnectBtn'); p.wait_for_timeout(400)
    p.click('#connectBtn'); p.wait_for_timeout(3800)
    check(p.evaluate("isCalibrating"), 'old calibration timer cannot end the new calibration'); a.close()

@test
def ble_no_duplicate_session_on_slow_autosave(b, base):
    "Disconnect during a slow first auto-save updates that record (no duplicate)"
    a = App(b, base, settings={'autosaveSecs': 1}); p = a.open()
    p.evaluate("saveSession = (function(o){ return async function(...x){ await new Promise(r=>setTimeout(r,900)); return o.apply(this,x); }; })(saveSession); true")
    a.connect(1500); p.evaluate("for(let i=0;i<8;i++) __ble.hr([800+i*5],70)")
    p.wait_for_function("_autoSaveInProgress===true", timeout=5000); p.evaluate("disconnect(true)"); p.wait_for_timeout(3500)
    check(p.evaluate(DB_COUNT) == 1, 'one stored session'); a.close()

# ───────────────────────────── protocols, SRI, settings ─────────────────────────────
@test
def protocols_any_time(b, base):
    "A protocol can be started, replaced and stopped at any time while recording"
    a = App(b, base); p = a.open(); a.connect()
    p.click('#changeProtocolBtn'); p.wait_for_timeout(300); p.click('#builtinProtocolList .protocol-option:nth-child(2) button'); p.wait_for_timeout(400)
    check(p.evaluate("protocolRunning"), 'started immediately mid-recording')
    check(p.evaluate("eventMarkers.some(m=>m.type.startsWith('Start: '))"), 'phase-start marker written automatically')
    p.click('#changeProtocolBtn'); p.wait_for_timeout(300); p.click('#builtinProtocolList .protocol-option:nth-child(1) button'); p.wait_for_timeout(400)
    check(any('already running' in m for m in a.dialogs) and p.evaluate("eventMarkers.some(m=>m.type==='Protocol switched')"), 'replacing asks for confirmation and is logged')
    p.click('#protocolStopBtn'); p.wait_for_timeout(200); p.click('#startProtocolBtn'); p.wait_for_timeout(300)
    check(p.evaluate("protocolRunning"), 'Start button restarts a stopped protocol'); a.close()

@test
def sri_can_be_switched_off(b, base):
    "SRI off hides every SRI element and skips its computation"
    a = App(b, base); p = a.open()
    vis = lambda sel: p.evaluate(f"(()=>{{const e=document.querySelector('{sel}');return !!e&&getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0}})()")
    check(not vis('.sri-container'), 'SRI (exploratory) is off by default')
    p.click('#settingsBtn'); p.wait_for_timeout(400); p.evaluate("document.getElementById('showSRIToggle').click()")
    check(vis('.sri-container'), 'SRI panel shown when switched on'); p.evaluate("document.getElementById('showSRIToggle').click()"); p.evaluate("closeSettings()")
    check(not vis('.sri-container'), 'SRI panel hidden'); p.evaluate("switchTab('history')"); p.wait_for_timeout(250)
    check(not vis('#tab-history th.sri-el'), 'history SRI column hidden'); p.evaluate("switchTab('record')")
    a.connect(1500); p.evaluate("for(let i=0;i<60;i++) __ble.hr([800+Math.round(Math.random()*40)],70)"); p.wait_for_timeout(400)
    check(p.evaluate("sriScore===0 && rrIntervals.length>=50"), 'no SRI computed while off'); a.close()

@test
def settings_persist_export_import_reset(b, base):
    "Appearance and per-plot settings persist; export/import/reset round-trip"
    a = App(b, base); p = a.open()
    p.click('#settingsBtn'); p.wait_for_timeout(400); p.click('#accentGroup [data-val="emerald"]'); p.click('#densityGroup [data-val="compact"]'); p.wait_for_timeout(400)
    p.evaluate("saveChartPref('rr',{color:'#123456'})")
    p.reload(); p.wait_for_timeout(1200)
    css = lambda v: p.evaluate(f"getComputedStyle(document.documentElement).getPropertyValue('{v}').trim()")
    check(css('--accent-primary') == '#10b981' and p.evaluate("document.body.classList.contains('density-compact')"), 'appearance persists after reload')
    p.click('#settingsBtn'); p.wait_for_timeout(400)
    with p.expect_download() as d: p.click('#exportSettingsBtn')
    data = json.load(open(d.value.path()))
    check(data['app'] == 'CardioTrace' and data['settings']['chartPrefs']['rr']['color'] == '#123456', 'settings file contains appearance and plot preferences')
    p.evaluate("appSettings.appearance.accent='rose'; appSettings.chartPrefs={}; saveSettings()")
    p.set_input_files('#importSettingsFile', d.value.path()); p.wait_for_timeout(1800)
    check(css('--accent-primary') == '#10b981' and p.evaluate("appSettings.chartPrefs.rr.color") == '#123456', 'import restores everything')
    p.click('#settingsBtn'); p.wait_for_timeout(300); p.click('#resetAllSettingsBtn'); p.wait_for_timeout(1800)
    check(css('--accent-primary') == '#6366f1', 'reset returns to defaults'); a.close()

# ───────────────────────────── plots, report, history, export ─────────────────────────────
@test
def plot_tools_and_downloads(b, base):
    "Per-plot settings are applied, persist and reset; PNG, SVG and CSV downloads are valid"
    a = App(b, base); p = a.open(); p.evaluate(SEED_RR, 400); p.evaluate("refreshAllCharts()"); p.wait_for_timeout(800)
    p.click('#rrItem .ct-btn[data-act="cfg"]'); p.wait_for_timeout(250)
    p.evaluate("""(()=>{const s=(f,v)=>{const e=document.querySelector(`#chartPopover [data-f="${f}"]`); e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));};
        s('color','#00ff88'); s('yMode','fixed'); s('yMin','700'); s('yMax','1000'); s('win','60');})()"""); p.wait_for_timeout(500)
    g = p.evaluate("(()=>{const c=document.getElementById('rrChart');return {c:c.data[0].line.color,yr:c._fullLayout.yaxis.range.map(Math.round),span:c.data[0].x[c.data[0].x.length-1]-c.data[0].x[0]}})()")
    check(g['c'] == '#00ff88' and g['yr'] == [700, 1000] and g['span'] <= 61, f"colour, fixed y-range and 60 s window applied ({g})")
    p.click('#chartPopover [data-act="reset"]'); p.wait_for_timeout(400)
    check(p.evaluate("document.getElementById('rrChart').data[0].line.color") == '#ec4899', 'reset restores defaults'); p.keyboard.press('Escape')
    for fmt, magic in (('png', b'\x89PNG'), ('svg', b'<svg'), ('csv', b'time_s,rmssd_ms')):
        p.click('#rollingRMSSDItem .ct-btn[data-act="menu"]'); p.wait_for_timeout(200)
        with p.expect_download(timeout=60000) as d: p.click(f'#chartPopover [data-dl="{fmt}"]')
        check(magic in open(d.value.path(), 'rb').read(400), f'{fmt.upper()} download is valid')
    check(not a.errors, 'no page errors'); a.close()

@test
def report_sections(b, base):
    "The report contains only the selected sections"
    a = App(b, base); p = a.open(); p.evaluate(SEED_RR, 300); p.evaluate("refreshAllCharts(); updateStats(); appSettings.report.scale=2"); p.wait_for_timeout(800)
    def rep():
        with p.expect_popup(timeout=120000) as pop: p.evaluate("generatePDFReport()")
        pg = pop.value; pg.wait_for_load_state(); h = pg.content(); pg.close(); return h
    p.evaluate("(()=>{const on=new Set(REPORT_PRESETS.tables()); REPORT_SECTIONS.forEach(s=>appSettings.report.sections[s.id]=on.has(s.id));})()")
    h = rep(); check('<img' not in h and 'Time Domain Analysis' in h and 'Signal Overview' not in h, 'tables preset: no plots, no empty plot sections')
    p.evaluate("(()=>{const on=new Set(REPORT_PRESETS.charts()); REPORT_SECTIONS.forEach(s=>appSettings.report.sections[s.id]=on.has(s.id)); appSettings.report.sections.hr=false; appSettings.report.sections.vagal=false;})()")
    h = rep(); check(h.count('<img') == 4 and 'Time Domain Analysis' not in h, 'charts preset: only the 4 selected plots are embedded')
    p.evaluate("REPORT_SECTIONS.forEach(s=>appSettings.report.sections[s.id]=true); appSettings.showSRI=true")
    h = rep()
    check('exploratory' in h and not any(w in h for w in ('Clinical Note', 'Excellent Recovery', 'Poor Recovery', 'Recommended Action', 'risk marker', 'Cole CR', 'Bauer A')),
          'report: SRI labelled exploratory; no clinical notes, recovery categories or recommendations')
    p.evaluate("appSettings.showSRI=false")
    h = rep(); check('Stress Recovery Index' not in h and 'Time Domain Analysis' in h, 'SRI off removes every SRI element'); a.close()

@test
def export_header_of_stored_session(b, base):
    "A stored session's exported header describes that session, not the live recording"
    a = App(b, base); p = a.open()
    p.evaluate(SESSION, {'n': 100, 'name': 'stored'}); p.evaluate("rrIntervals=[800,810];timestamps=[1,2];eventMarkers=[]")
    p.evaluate("switchTab('history')"); p.wait_for_timeout(400)
    with p.expect_download() as d: p.evaluate("bulkDownloadSessions()")
    z = zipfile.ZipFile(d.value.path()); txt = z.read(z.namelist()[0]).decode()
    check('# Duration: 1m 40s' in txt, 'header duration comes from the stored session'); a.close()

@test
def history_filter_and_tag_escaping(b, base):
    "History filters survive auto-save refreshes; hostile tags are rendered as text"
    a = App(b, base); p = a.open()
    p.evaluate(SESSION, {'n': 5, 'name': 'a', 'tags': ['alpha']}); p.evaluate(SESSION, {'n': 5, 'name': 'b', 'tags': ['beta']}); p.evaluate("updateHistoryBadge()")
    p.evaluate("switchTab('history')"); p.wait_for_timeout(400); p.select_option('#tagFilter', 'beta'); p.evaluate("updateHistoryBadge()"); p.wait_for_timeout(400)
    check(p.evaluate("document.getElementById('tagFilter').value") == 'beta', 'tag filter keeps its selection')
    p.evaluate("switchTab('record'); sessionTags=['a\"b<i>x</i>']; renderTags();"); p.wait_for_timeout(200)
    check(p.evaluate("document.querySelectorAll('.tag-chip i').length") == 0, 'tag with HTML is rendered as text')
    p.evaluate("document.querySelector('.tag-chip-remove').click()"); check(p.evaluate("sessionTags.length") == 0, 'such a tag can still be removed'); a.close()

@test
def responsive_layout_without_overflow(b, base):
    "No clipped or overflowing content from 240 px to 3440 px on every tab"
    js = """(tab)=>{ switchTab(tab); const iw=innerWidth;
      const ok=e=>{ for(let a=e;a&&a!==document.body&&a!==document.documentElement;a=a.parentElement){ const cs=getComputedStyle(a);
        if(cs.position==='fixed'||cs.display==='none'||cs.visibility==='hidden') return false;
        if(a!==e&&cs.overflowX!=='visible'&&a.getBoundingClientRect().right<=iw+1) return false;} return true; };
      return [...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect(); return r.width>0&&r.right>iw+1&&ok(e)}).length; }"""
    bad = []
    for (w, h) in [(240, 500), (280, 560), (320, 568), (360, 740), (390, 844), (768, 1024), (1280, 800), (1920, 1080), (2560, 1080), (3440, 1440)]:
        a = App(b, base, w, h); p = a.open(600)
        for tab in ('record', 'history', 'analyze', 'subjects', 'export'):
            n = p.evaluate(js, tab); p.wait_for_timeout(80)
            if n: bad.append((f'{w}x{h}', tab, n))
        a.close()
    check(not bad, f'0 overflowing elements in 50 size/tab combinations {bad[:3]}')

# ───────────────────────────── Maintenance review (2026-11) ─────────────────────────────
HR_UUID = '00002a37-0000-1000-8000-00805f9b34fb'

@test
def stored_session_edits_keep_data(b, base):
    "Renaming a stored session keeps its date and statistics; editing a subject keeps createdAt / notes"
    a = App(b, base); p = a.open()
    sid = p.evaluate(SESSION, {'n': 5, 'name': 'orig'})
    before = p.evaluate(f"loadSession({sid})")
    p.wait_for_timeout(50)
    p.evaluate(f"updateSession({sid}, {{filename: 'renamed'}})")
    after = p.evaluate(f"loadSession({sid})")
    check(after['filename'] == 'renamed', 'rename applied')
    check(after['stats'] == before['stats'] and after['date'] == before['date'] and after['timestamp'] == before['timestamp'],
          f"stats and date unchanged by rename {after['stats']}")
    r = p.evaluate("""async()=>{ const id = await saveSubject({name:'Ana',age:30,createdAt:'2020-01-01T00:00:00.000Z',notes:'n'});
        document.getElementById('editSubjectId').value=id; document.getElementById('editSubjectName').value='Ana B';
        document.getElementById('editSubjectAge').value='31'; await saveSubjectEdit(); return await loadSubject(id); }""")
    check(r['name'] == 'Ana B' and r['createdAt'].startswith('2020') and r['notes'] == 'n', f'subject edit keeps createdAt/notes {r}')
    a.close()

@test
def protocol_runner_edge_cases(b, base):
    "Deleting the running protocol stops it cleanly; a finished protocol's banner cannot hide the next one"
    a = App(b, base); p = a.open(); a.connect(1800)
    p.evaluate("""async()=>{ window.confirm=()=>true; const id = await saveProtocol({name:'P',phases:[{name:'A',durationSecs:2,autoMark:true}]});
        chooseProtocol(await loadProtocol(id)); await confirmDeleteProtocol(id); }""")
    p.wait_for_timeout(3000)
    check(not a.errors and not p.evaluate("protocolRunning"), f'no timer errors after deleting the running protocol {a.errors[:1]}')
    p.evaluate("()=>{ chooseProtocol({id:'x',name:'Q',phases:[{name:'A',durationSecs:1}]}); }")
    p.wait_for_timeout(2500)
    p.evaluate("()=>{ chooseProtocol({id:'y',name:'R',phases:[{name:'B',durationSecs:60}]}); }")
    p.wait_for_timeout(6000)
    check(p.evaluate("protocolRunning && document.getElementById('protocolRunnerPanel').style.display !== 'none'"),
          'runner of a new protocol stays visible after the previous completion banner times out'); a.close()

@test
def hr_packet_parsing(b, base):
    "HR parser honours the Energy Expended flag and ignores a malformed trailing byte"
    a = App(b, base); p = a.open(); a.connect(1800)
    fire = f"""(bytes)=>{{ const c=__chars['{HR_UUID}']; c.value=new DataView(new Uint8Array(bytes).buffer); c.dispatchEvent(new Event('characteristicvaluechanged')); }}"""
    u = round(0.8 * 1024)
    p.evaluate(fire, [0x18, 70, 0x2C, 0x01, u & 255, u >> 8])
    rr = p.evaluate("rawRRIntervals")
    check(len(rr) == 1 and abs(rr[0] - 799.8) < 0.1, f'Energy Expended is not read as an RR interval {rr}')
    p.evaluate(fire, [0x10, 70, u & 255, u >> 8, 0x01])
    check(not a.errors and p.evaluate("rawRRIntervals.length") == 2, f'trailing byte ignored without error {a.errors[:1]}'); a.close()

@test
def export_metadata_and_csv_escaping(b, base):
    "CSV header states the real calibration; annotations are RFC 4180 quoted; every event appears once; long sessions do not overflow"
    a = App(b, base, settings={'calibrationSecs': 2}); p = a.open(); a.connect(3000)
    for _ in range(5): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(250)
    hdr = p.evaluate("generateMetadataHeader({live:true})")
    check('Calibration Period: 2 seconds' in hdr, 'live header uses the configured calibration (2 s)')
    csv = p.evaluate("""()=>rrCsvBody([800,810,820],[1,2,3],[{time:1.1,type:'Note',annotation:'a, "b"\\nc'},{time:9,type:'Late',annotation:''}])""")
    check('"a, ""b""\nc"' in csv and csv.count('Late') == 1 and csv.count('Note') == 1, f'quoted annotation, no lost or duplicated events: {csv!r}')
    sid = p.evaluate(SESSION, {'n': 3, 'name': 'old'})
    check('Calibration Period: not recorded' in p.evaluate(f"(async()=>storedSessionCSV(await loadSession({sid})))()"),
          'stored session without calibration info is not given a made-up value')
    check(p.evaluate("()=>{ try { computeSessionMetrics({rrIntervals:new Array(200000).fill(800)}); return true } catch(e) { return false } }"),
          'session metrics on 200 000 beats do not overflow the stack'); a.close()

@test
def user_text_is_escaped(b, base):
    "Names with quotes or markup render as text and stay selectable"
    a = App(b, base); p = a.open()
    p.evaluate("""async()=>{ await saveSubject({name:'Ana "La" <b>P</b>',age:40}); openSubjectPicker(); }""")
    p.wait_for_timeout(300)
    p.locator('#subjectPickerList .subject-option').nth(1).click(); p.wait_for_timeout(200)
    check(p.evaluate("currentSubjectName") == 'Ana "La" <b>P</b>' and not a.errors, f'subject with quotes selectable {a.errors[:1]}')
    p.evaluate(SESSION, {'n': 3, 'name': '<img src=x onerror=window.__xss=1>', 'tags': ['<i>t</i>']})
    p.evaluate("switchTab('history')"); p.wait_for_timeout(400)
    p.evaluate("switchTab('export')"); p.wait_for_timeout(400)
    check(not p.evaluate("window.__xss") and p.evaluate("!document.querySelector('.session-card img, .export-session-name img, .session-tag i')"),
          'session names and tags are not interpreted as HTML'); a.close()

@test
def restored_session_and_deletions(b, base):
    "A restored session is dated by its own start; deleted subjects unassign sessions; the live session cannot be deleted"
    a = App(b, base); p = a.open(); a.connect(1800)
    for _ in range(4): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(100)
    p.evaluate("window.confirm=()=>true; window.alert=()=>{}; autoSaveSession()"); p.wait_for_timeout(400)
    live = p.evaluate("currentSessionId")
    p.evaluate(f"(async()=>{{ await confirmAndDeleteSession({live}); }})()")
    sid = p.evaluate(SESSION, {'n': 3, 'name': 'other'})
    p.evaluate("clearAllSessions()"); p.wait_for_timeout(300)
    check(p.evaluate(DB_COUNT) == 1 and p.evaluate(f"loadSession({live}).then(s=>!!s)") and not p.evaluate(f"loadSession({sid}).then(s=>!!s)"),
          'the session being recorded survives Delete and Delete-all; other sessions are removed')
    p.evaluate("disconnect(true)"); p.wait_for_timeout(500)
    old = p.evaluate(SESSION, {'n': 60, 'name': 'old'})
    p.evaluate(f"restoreSession({old})"); p.wait_for_timeout(800)
    check('# Date: 2026-01-02' in p.evaluate("generateMetadataHeader({live:true})"),
          'export of a restored session is dated by that session, not by the previous live recording')
    r = p.evaluate("""async()=>{ const id=await saveSubject({name:'Bo',age:40}); currentSubjectId=id; currentSubjectName='Bo';
        const sid=await saveSession({startTime:Date.now(),filename:'s',rrIntervals:[800,800],timestamps:[1,2],eventMarkers:[],avgRR:800,rmssd:0});
        await confirmDeleteSubject(id); return await loadSession(sid); }""")
    check(r['subjectId'] is None and r['subjectName'] == 'Bo', f"deleting a subject unassigns its sessions {r['subjectId']}"); a.close()

@test
def events_during_calibration(b, base):
    "An event marked during calibration gets a negative time on the RR clock, not 0"
    a = App(b, base, settings={'calibrationSecs': 3}); p = a.open(); p.click('#connectBtn'); p.wait_for_timeout(600)
    p.evaluate("addEventMarker()")
    t = p.evaluate("eventMarkers[0].time")
    check(-3 < t < -1, f'event time during calibration is negative ({t:.2f} s)'); a.close()

@test
def robustness_third_scan(b, base):
    "Late auto-save after a reset; dates across midnight; whole-recording metrics in views; no IndexedDB; half-failed connect"
    a = App(b, base); p = a.open(); a.connect(1800)
    for _ in range(4): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(50)
    r = p.evaluate("""async()=>{ const orig = saveSession; window.saveSession = async (...x) => { await new Promise(r=>setTimeout(r,400)); return orig(...x); };
        const pending = autoSaveSession(); await new Promise(r=>setTimeout(r,50));
        await performSessionReset(false); await pending; window.saveSession = orig; return currentSessionId; }""")
    check(r is None, f'an auto-save finishing after a reset does not re-attach the pre-reset record ({r})')
    check(p.evaluate("""()=>{ const y=new Date(); y.setDate(y.getDate()-1); y.setHours(23,59,0,0); return formatDate(y.toISOString()).startsWith('Yesterday'); }"""),
          'late yesterday is shown as "Yesterday", not "Today"')
    m = p.evaluate("""async()=>{ const rr=[]; const ts=[]; let t=0; for(let i=0;i<120;i++){ const v=800+(i%2?50:-50); rr.push(v); t+=v/1000; ts.push(t);}
        const id = await saveSession({startTime:Date.now(),filename:'w',rrIntervals:rr,timestamps:ts,eventMarkers:[],avgRR:800,rmssd:1});
        switchTab('analyze'); switchAnalyzeSubtab('summary'); await new Promise(r=>setTimeout(r,400));
        return { shown: document.getElementById('analyzeSummaryContent').innerText, whole: computeSessionMetrics(await loadSession(id)).rmssd }; }""")
    check(f"{m['whole']:.1f} ms" in m['shown'], f"Analyze summary shows the whole-recording RMSSD ({m['whole']:.1f} ms)"); a.close()

    a = App(b, base)
    a.p.add_init_script("indexedDB.open = () => { const r = {}; setTimeout(() => { r.error = new DOMException('blocked'); r.onerror && r.onerror(); }, 0); return r; };")
    p = a.open(1500)
    check(p.evaluate("!!grid") and 'not available' in p.evaluate("document.getElementById('toastHost')?.innerText || ''"), 'without IndexedDB the app still initialises and warns the user')
    for tab in ('history', 'analyze', 'subjects', 'export', 'record'): p.evaluate(f"switchTab('{tab}')"); p.wait_for_timeout(150)
    check(not [e for e in a.errors if 'IndexedDB unavailable' not in e], f'all tabs render without storage {a.errors[:2]}'); a.close()

    a = App(b, base); p = a.open()
    p.evaluate("""()=>{ const orig = navigator.bluetooth.requestDevice; navigator.bluetooth.requestDevice = async (...x) => { const d = await orig(...x);
        const c = d.gatt.connect; d.gatt.connect = async () => { const s = await c(); return { getPrimaryService: async u => { if (u.startsWith('0000180d')) throw new Error('boom'); return s.getPrimaryService(u); } }; }; window.__dev=d; return d; }; }""")
    p.click('#connectBtn'); p.wait_for_timeout(800)
    check(not p.evaluate("__dev.gatt.connected"), 'a connection that fails half-way closes the Bluetooth link'); a.close()

@test
def artifact_filter_reanchoring(b, base):
    "One wrong reference beat no longer locks the filter; ectopic pairs are still rejected; live and batch agree"
    a = App(b, base); p = a.open(); a.connect(1800)
    p.evaluate("__ble.hr([1500],70)")
    for _ in range(20): p.evaluate("__ble.hr([800,805],70)"); p.wait_for_timeout(20)
    q = p.evaluate("({raw: rawRRIntervals.length, clean: rrIntervals.length})")
    check(q['clean'] == q['raw'], f"after a wrong first beat the following 40 normal beats are kept ({q['clean']}/{q['raw']})")
    clean = lambda rr: p.evaluate("(rr)=>cleanRRData(rr, rr.map((_,i)=>i)).rr", rr)
    ect = clean([800, 800, 800, 480, 1120, 800, 800, 450, 1150, 800])
    check(ect == [800, 800, 800, 800, 800, 800], f'isolated short-long ectopic pairs are rejected {ect}')
    step = clean([900] * 5 + [550] * 5)
    check(step == [900] * 5 + [550] * 5, f'a sustained level change is accepted after {3} consistent beats {step}')
    live = p.evaluate("rrIntervals.slice()")
    batch = p.evaluate("cleanRRData(rawRRIntervals, rawTimestamps).rr")
    check(live == batch, 'live filter and batch cleaning give the same clean series'); a.close()

@test
def beat_times_within_a_packet(b, base):
    "Several RR values in one notification get distinct beat times (cumulative RR); time never runs backwards"
    a = App(b, base); p = a.open(); a.connect(1800)
    p.wait_for_timeout(1500)
    p.evaluate("__ble.hr([800,820,780],70)"); p.wait_for_timeout(300)
    p.evaluate("__ble.hr([2000,2000],70)")      # intervals longer than the gap since the last packet
    t = p.evaluate("rawTimestamps.slice()")
    d = [round(t[i+1] - t[i], 3) for i in range(len(t) - 1)]
    check(len(t) == 5 and abs(d[0] - 0.82) < 0.002 and abs(d[1] - 0.78) < 0.002, f'beats of one packet spaced by their RR intervals {d[:2]}')
    check(all(x >= 0 for x in d) and t[0] >= 0, f'beat times never decrease and never go below 0 {d}')
    check(p.evaluate("timestamps.length === rrIntervals.length && timestamps.every((v,i)=>!i||v>=timestamps[i-1])"),
          'clean series keeps monotonic time stamps')
    check(p.evaluate("JSON.stringify(packetBeatTimes([800,800],10,9.5)) === JSON.stringify([9.5,10])"),
          'a beat that would precede the previous one is clamped to it'); a.close()

# ───────────────────────────── Other RR sources ─────────────────────────────
NAME_DEVICE = """(name)=>{ const orig = navigator.bluetooth.requestDevice;
    navigator.bluetooth.requestDevice = async (...x) => { const d = await orig(...x); d.name = name; return d; }; }"""

@test
def generic_ble_devices(b, base):
    "Any standard BLE HR sensor: device stored with the session; warnings for no RR, no ECG and pulse-derived data"
    a = App(b, base); p = a.open(); p.evaluate(NAME_DEVICE, 'HRM-Pro:123456'); a.connect(1800)
    for _ in range(4): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(50)
    p.evaluate("autoSaveSession()"); p.wait_for_timeout(400)
    s = p.evaluate("loadSession(currentSessionId)")
    check(s['device'] == {'name': 'HRM-Pro:123456', 'source': 'ecg'}, f"device and source stored with the session {s['device']}")
    check('# Device: HRM-Pro:123456 — ECG chest strap' in p.evaluate("generateMetadataHeader({live:true})"), 'CSV header names the device')
    p.wait_for_timeout(5000)
    check('not available' in p.evaluate("document.getElementById('ecgChart').innerText"), 'device without ECG: ECG plot says so instead of staying empty')
    fire = f"""()=>{{ const c=__chars['{HR_UUID}']; c.value=new DataView(new Uint8Array([0x00,72]).buffer); c.dispatchEvent(new Event('characteristicvaluechanged')); }}"""
    for _ in range(10): p.evaluate(fire)
    check('no RR intervals' in (p.evaluate("document.getElementById('deviceNotice')?.textContent") or ''), 'HR-only device: visible notice that no RR intervals arrive')
    p.evaluate("__ble.hr([800],70)")
    check(p.evaluate("document.getElementById('deviceNotice').hidden"), 'notice disappears once RR intervals arrive'); a.close()

    a = App(b, base); p = a.open(); p.evaluate(NAME_DEVICE, 'Polar Verity Sense'); a.connect(1800)
    check('PPG' in (p.evaluate("document.getElementById('deviceNotice')?.textContent") or ''), 'optical sensor: pulse-derived caution shown')
    a.close()
    a = App(b, base); p = a.open(); a.connect(1800)     # unnamed device that streams ECG (Polar H10 path)
    p.evaluate("__ble.ecg(73,0)")
    check(p.evaluate("sessionDeviceInfo.source") == 'ecg' and not a.errors, 'an ECG stream marks the source as ECG chest strap'); a.close()

def _import(p, files):
    p.set_input_files('#importRRFile', files=[{'name': n, 'mimeType': 'text/plain', 'buffer': c.encode()} for n, c in files])
    p.wait_for_timeout(1200)

@test
def import_rr_files(b, base):
    "RR files (one per line in ms or s, CSV/TSV tables, CardioTrace CSV) become stored sessions; bad files are reported"
    a = App(b, base); p = a.open()
    import math
    rr = [round(800 + 40 * math.sin(i / 5) + (i % 3) * 5) for i in range(120)]
    _import(p, [('elite.txt', '\n'.join(map(str, rr))),
                ('kubios.txt', '\n'.join(f'{v/1000:.3f}' for v in rr)),
                ('app.csv', 'Time;RR (ms)\n' + '\n'.join(f'{i},5;{v},0' for i, v in enumerate(rr))),
                ('two.tsv', '\n'.join(f'{(i+1)*0.8:.3f}\t{v/1000:.3f}' for i, v in enumerate(rr))),
                ('comma.txt', '\n'.join(f'{v/1000:.3f}'.replace('.', ',') for v in rr)),
                ('pairs.csv', '\n'.join(f'{i+1},{v}' for i, v in enumerate(rr))),
                ('junk.txt', 'hello\nworld\n')])
    ss = sorted(p.evaluate("loadSessions()"), key=lambda s: s['id'])
    check(len(ss) == 6, f'6 valid files imported, the invalid one skipped ({len(ss)})')
    check(all(len(s['rawRRIntervals']) == 120 and abs(s['rawRRIntervals'][0] - rr[0]) < 0.6 for s in ss),
          'ms, seconds, decimal-comma CSV, two-column TSV, decimal-comma list and integer-pair CSV all give the same RR series')
    check(all(s['importedFrom'] and s['importedFrom']['startEstimated'] and s['rrIntervals'] for s in ss), 'imported sessions carry their source and a clean series')
    check('✗ junk.txt' in p.evaluate("document.getElementById('toastHost')?.innerText || ''"), 'the invalid file is reported, not silently dropped')

    sid = p.evaluate("""async()=>{ const rr=[],ts=[]; let t=0; for(let i=0;i<80;i++){ const v=850+(i%5)*10; t+=v/1000; rr.push(v); ts.push(+t.toFixed(3)); }
        return await saveSession({startTime:Date.parse('2026-03-04T05:06:07Z'),filename:'round trip',rrIntervals:rr,timestamps:ts,rawRRIntervals:rr,rawTimestamps:ts,
          eventMarkers:[{time:ts[10],type:'Note',annotation:'a, "b"'}],tags:['x'],avgRR:870,rmssd:5,sri:0,calibrationSecs:8,
          device:{name:'Polar H10 ABC',source:'ecg'}}); }""")
    csv = p.evaluate(f"(async()=>storedSessionCSV(await loadSession({sid})))()")
    _import(p, [('roundtrip.csv', csv)])
    r = p.evaluate("loadSessions().then(a=>a.find(s=>s.importedFrom && s.importedFrom.filename==='roundtrip.csv'))")
    o = p.evaluate(f"loadSession({sid})")
    check(r and r['filename'] == 'round trip' and r['startTime'] == o['startTime'] and r['rawRRIntervals'] == o['rrIntervals'] and r['timestamps'] == o['timestamps'],
          'CardioTrace CSV round trip keeps name, start time, RR values and time stamps')
    check(r['eventMarkers'][0]['annotation'] == 'a, "b"' and r['tags'] == ['x'] and r['device'] == o['device'] and r['calibrationSecs'] == 8,
          'round trip keeps events, tags, device and calibration')
    p.evaluate(f"restoreSession({r['id']})"); p.wait_for_timeout(800)
    h = p.evaluate("generateMetadataHeader({live:true})")
    check('# Source: imported file roundtrip.csv' in h and 'not applicable (imported file)' in h, 'export of a restored import states its source')
    p.evaluate("switchTab('history')"); p.wait_for_timeout(400)
    check('Imported' in p.evaluate("document.getElementById('historyContent').innerText") and not a.errors, f'history shows imported sessions {a.errors[:1]}')
    a.close()

# ───────────────────────────── Artifact & ectopic-beat options ─────────────────────────────
RAW_WITH_ECTOPICS = """()=>{ const rr=[], ts=[]; let t=0;
    for (let i=0;i<400;i++){ let v=850+40*Math.sin(i/6); if (i%50===25) v=560; if (i%50===26) v=1140; t+=v/1000; rr.push(Math.round(v)); ts.push(+t.toFixed(3)); }
    return {rr, ts}; }"""

@test
def live_artifact_methods(b, base):
    "Live: % and running-median methods; the method is fixed per recording and stored / exported with it"
    a = App(b, base, settings={'artifactMethod': 'percent', 'artifactPercent': 20}); p = a.open(); a.connect(1800)
    for v in [800, 800, 1000, 900, 880]: p.evaluate(f"__ble.hr([{v}],70)"); p.wait_for_timeout(30)
    check(p.evaluate("rrIntervals.slice()") == [800, 800, 900, 880] or [round(x) for x in p.evaluate("rrIntervals.slice()")] == [800, 800, 900, 880],
          'percent method: +25 % beat rejected, +12.5 % accepted')
    p.evaluate("appSettings.artifactMethod='delta'; appSettings.artifactThreshold=500")      # change mid-recording
    p.evaluate("__ble.hr([1150],70)")
    check(len(p.evaluate("rrIntervals")) == 4, 'a settings change does not alter the running recording (still 20 %)')
    p.evaluate("autoSaveSession()"); p.wait_for_timeout(400)
    f = p.evaluate("loadSession(currentSessionId).then(s=>s.artifactFilter)")
    check(f and f['method'] == 'percent' and f['percent'] == 20, f'artifact filter stored with the session {f}')
    check('# Artifact Filter: 250–2000 ms; |RR − previous accepted RR| ≤ 20 %' in p.evaluate("generateMetadataHeader({live:true})"), 'CSV header states the filter'); a.close()

    a = App(b, base, settings={'artifactMethod': 'median', 'artifactMedianLevel': 'strong'}); p = a.open(); a.connect(1800)
    for v in [800, 810, 790, 805, 800, 960, 795, 805]: p.evaluate(f"__ble.hr([{v}],70)"); p.wait_for_timeout(30)
    check(960 not in [round(x) for x in p.evaluate("rrIntervals")] and len(p.evaluate("rrIntervals")) == 7, 'running-median method (strong, 15 %) rejects a +20 % beat')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def retrospective_artifact_methods(b, base):
    "Retrospective: every method flags the ectopic pairs; correction keeps duration; raw untouched; re-cleaning is reversible"
    a = App(b, base); p = a.open()
    r = p.evaluate(f"""()=>{{ const d=({RAW_WITH_ECTOPICS})(); const out={{}};
        for (const [k,cfg] of Object.entries({{
            delta:{{method:'delta',deltaMs:150,correction:'remove'}}, percent:{{method:'percent',percent:20,correction:'interpolate'}},
            median:{{method:'median',centered:true,level:'medium',correction:'remove'}}, lipR:{{method:'lipponen',correction:'remove'}},
            lipC:{{method:'lipponen',correction:'interpolate',iterative:true}} }})) {{
            const res=applyArtifactCorrection(d.rr,d.ts,cfg);
            out[k]={{n:res.rr.length, flagged:res.flagged, sum:res.rr.reduce((x,y)=>x+y,0), counts:res.counts, mono:res.times.every((v,i)=>!i||v>=res.times[i-1])}};
        }}
        out.rawSum=d.rr.reduce((x,y)=>x+y,0); return out; }}""")
    ect = {25 + 50 * k for k in range(8)}
    for k in ('delta', 'percent', 'median', 'lipR'):
        check(ect <= set(r[k]['flagged']), f"{k}: all 8 ectopic beats flagged ({len(r[k]['flagged'])} flagged)")
    check(r['percent']['n'] == 400, 'percent + interpolation keeps every beat (values replaced)')
    check(r['lipC']['counts']['ectopic'] >= 8 and abs(r['lipC']['sum'] - r['rawSum']) < 2 and r['lipC']['mono'],
          f"automatic correction realigns ectopic beats and preserves total duration ({r['lipC']['counts']})")

    sid = p.evaluate(f"""async()=>{{ const d=({RAW_WITH_ECTOPICS})();
        return await saveSession({{startTime:Date.parse('2026-02-01T08:00:00Z'),filename:'ect',rrIntervals:d.rr,timestamps:d.ts,rawRRIntervals:d.rr,rawTimestamps:d.ts,
          eventMarkers:[],avgRR:850,rmssd:20,sri:0}}); }}""")
    p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(600)
    p.evaluate("openArtifactPanel()"); p.wait_for_timeout(300)
    p.click('#artMethodGroup [data-val="lipponen"]'); p.click('#artCorrectionGroup [data-val="interpolate"]'); p.wait_for_timeout(300)
    check('ectopic' in p.inner_text('#artifactSummary') and p.evaluate("!!document.getElementById('artifactPreviewChart').data"), 'panel previews the flagged beats')
    p.click('#artifactApplyBtn'); p.wait_for_timeout(1200)
    s = p.evaluate(f"loadSession({sid})")
    raw0 = p.evaluate(f"({RAW_WITH_ECTOPICS})().rr")
    check(s['artifactFilter']['method'] == 'lipponen' and s['rawRRIntervals'] == raw0 and s['rrIntervals'] != raw0,
          'applying to the shown session re-cleans it from raw; raw unchanged')
    check('Lipponen' in p.evaluate("generateMetadataHeader({live:true})"), 'restored view and its export describe the new filter')
    p.evaluate(f"reprocessSession({sid}, {{method:'delta',deltaMs:300,correction:'remove'}})"); p.wait_for_timeout(400)
    s2 = p.evaluate(f"loadSession({sid})")
    check(s2['artifactFilter']['method'] == 'delta' and s2['rawRRIntervals'] == raw0, 're-cleaning with another method is possible (reversible)')

    sid2 = p.evaluate(f"""async()=>{{ const d=({RAW_WITH_ECTOPICS})(); return await saveSession({{startTime:Date.now(),filename:'ect2',rrIntervals:d.rr,timestamps:d.ts,rawRRIntervals:d.rr,rawTimestamps:d.ts,eventMarkers:[],avgRR:850,rmssd:20,sri:0}}); }}""")
    p.evaluate("window.confirm=()=>true; switchTab('export')"); p.wait_for_timeout(400)
    p.evaluate(f"exportSelectedIds = new Set([{sid},{sid2}]); updateExportSelectionUI()")
    p.click('#exportArtifactBtn'); p.wait_for_timeout(300)
    p.click('#artMethodGroup [data-val="median"]'); p.click('#artifactApplyBtn'); p.wait_for_timeout(1200)
    m = p.evaluate(f"Promise.all([{sid},{sid2}].map(loadSession)).then(a=>a.map(s=>s.artifactFilter.method))")
    check(m == ['median', 'median'], f'batch re-clean from the Export tab {m}')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

    a = App(b, base); p = a.open(); a.connect(1800)
    for _ in range(4): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(50)
    p.evaluate("autoSaveSession()"); p.wait_for_timeout(400)
    err = p.evaluate("reprocessSession(currentSessionId,{method:'delta',deltaMs:300}).then(()=>'',e=>e.message)")
    check('recorded' in err, 'the session being recorded cannot be re-cleaned'); a.close()

# ───────────────────────────── UX ─────────────────────────────
@test
def ux_context_and_navigation(b, base):
    "Guide when empty; saved-session banner with Close; Open buttons; no 0 badge; select-all; toasts instead of alerts"
    a = App(b, base); p = a.open()
    check(not p.evaluate("document.getElementById('sessionBanner').hidden") and 'CONNECT' in p.inner_text('#sessionBanner').upper(),
          'empty Record tab shows the get-started guide')
    check(p.evaluate("getComputedStyle(document.getElementById('historyBadge')).display") == 'none', 'no "0" badge on History')
    ids = [p.evaluate(SESSION, {'n': 60, 'name': f'S{i}'}) for i in range(3)]
    p.evaluate("switchTab('history')"); p.wait_for_timeout(400)
    p.click(f'.session-action-btn.open[data-id="{ids[1]}"]'); p.wait_for_timeout(800)
    t = p.inner_text('#sessionBanner')
    check(p.evaluate("currentTab") == 'record' and 'S1' in t and 'CLOSE' in t.upper(), 'Open loads the session; banner names it and offers Close')
    check(p.inner_text('#resetBtn').strip().upper().endswith('CLOSE SESSION'), 'Reset becomes "Close Session" for a saved session')
    n0 = len(a.dialogs)
    p.click('#sessionBanner [data-act="close"]'); p.wait_for_timeout(300)
    check(len(a.dialogs) == n0 and p.evaluate("rrIntervals.length") == 0 and 'CONNECT' in p.inner_text('#sessionBanner').upper(),
          'closing a saved session needs no confirmation and returns to the guide')
    p.evaluate("switchTab('export')"); p.wait_for_timeout(400)
    p.click('#exportCheckAll'); p.wait_for_timeout(300)
    check(p.evaluate("exportSelectedIds.size") == 3 and not p.evaluate("document.getElementById('exportArtifactBtn').disabled"),
          'header checkbox selects all listed sessions and enables the bulk actions')
    p.evaluate("exportData()"); p.wait_for_timeout(200)
    check(len(a.dialogs) == n0 and 'No data' in p.inner_text('#toastHost'), 'messages are non-blocking toasts, not alert dialogs')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def edge_cases_final_review(b, base):
    "Degenerate series, invalid values, inconsistent times, long recordings, odd files and settings, stale views"
    a = App(b, base, settings={'artifactRetro': {'method': 'xyz', 'correction': 'zzz', 'percent': 'abc', 'level': 'nope'}}); p = a.open()
    bad = p.evaluate("""()=>{ const cases = { empty:[[],[]], one:[[800],[1]], four:[[800,810,790,805],[1,2,3,4]],
        constant:[new Array(200).fill(800), Array.from({length:200},(_,i)=>i*.8)], allOut:[new Array(50).fill(3000), Array.from({length:50},(_,i)=>i*3)],
        invalid:[[800,NaN,810,Infinity,790,0,805,800,800,800,800,800], Array.from({length:12},(_,i)=>i)],
        shortTimes:[new Array(100).fill(800).map((v,i)=>v+(i%7)*9), Array.from({length:60},(_,i)=>i*.8)] };
      const cfgs = ['delta','percent','median','lipponen'].flatMap(m => ['remove','interpolate'].map(c => ({method:m, correction:c, deltaMs:300, percent:20, level:'medium', centered:m==='median'})));
      const out = [];
      for (const [k,[rr,ts]] of Object.entries(cases)) for (const c of cfgs) {
        try { const r = applyArtifactCorrection(rr, ts, c);
          if (r.rr.some(v=>!isFinite(v) || v<=0) || r.times.some(v=>!isFinite(v)) || r.rr.length !== r.times.length) out.push(k+'/'+c.method+'/'+c.correction); }
        catch(e) { out.push(k+'/'+c.method+'/'+c.correction+': '+e.message); } }
      return out; }""")
    check(not bad, f'every method returns finite, consistent series for degenerate / invalid input {bad[:3]}')
    ms = p.evaluate("""()=>{ const n=60000, rr=[], ts=[]; let t=0; for (let i=0;i<n;i++){ let v=850+40*Math.sin(i/6); if(i%2===0&&i%10<4) v=2500; t+=v/1000; rr.push(v); ts.push(t); }
        const t0=performance.now(); applyArtifactCorrection(rr,ts,{method:'lipponen',correction:'interpolate'}); return performance.now()-t0; }""")
    check(ms < 1500, f'automatic correction of 60 000 beats is interactive ({ms:.0f} ms)')
    check(p.evaluate("artPanelCfg().method") == 'lipponen' and p.evaluate("artPanelCfg().correction") == 'interpolate', 'corrupted retrospective settings fall back to defaults')
    _import(p, [('k.txt', '\n'.join(f'{(i+1)*0.8:.3f}   {(800 + i % 9 * 7)/1000:.3f}' for i in range(80)))])
    check('✓ k.txt' in p.evaluate("document.getElementById('toastHost')?.innerText || ''"), 'space-separated columns (Kubios text export) import')
    r = p.evaluate("""async()=>{ const rr=Array.from({length:120},(_,i)=>800+(i%5)*10);
        const id=await saveSession({startTime:Date.now(),filename:'mm',rrIntervals:rr,timestamps:rr.map((_,i)=>i*.8),rawRRIntervals:rr,rawTimestamps:rr.slice(0,90).map((_,i)=>i*.8),eventMarkers:[],sri:0});
        await reprocessSession(id,{method:'lipponen',correction:'interpolate'}); const s=await loadSession(id); return s.timestamps.every(isFinite) && s.timestamps.length===s.rrIntervals.length; }""")
    check(r, 're-cleaning a session with inconsistent raw time stamps stores valid times')
    sid = p.evaluate(SESSION, {'n': 60, 'name': 'shown'})
    p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(600)
    p.evaluate("window.confirm=()=>true"); p.evaluate(f"confirmAndDeleteSession({sid})"); p.wait_for_timeout(400)
    check(p.evaluate("shownSessionId") is None and p.evaluate("rrIntervals.length") == 0, 'deleting the open session closes its view')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

def build_fit(rr_ms, start_unix, big_endian_hrv=False, dev_field=False, compressed=False, with_session=True):
    """Minimal FIT file per the FIT protocol: file_id, optional session, a record message
    (optionally via a compressed-timestamp header), and HRV messages of 5 uint16 values each."""
    import struct
    fit_t = int(start_unix - 631065600)
    body = b''
    # file_id (local 0, global 0): type(0,uint8)=4 activity, time_created(4,uint32)
    body += bytes([0x40, 0, 0]) + struct.pack('<H', 0) + bytes([2, 0, 1, 0x00, 4, 4, 0x86])
    body += bytes([0x00, 4]) + struct.pack('<I', fit_t + 3600)      # created 1 h later than the session start
    if with_session:  # session (local 1, global 18): start_time (2, uint32)
        body += bytes([0x41, 0, 0]) + struct.pack('<H', 18) + bytes([1, 2, 4, 0x86])
        body += bytes([0x01]) + struct.pack('<I', fit_t)
    # record (local 2, global 20): timestamp(253,uint32), heart_rate(3,uint8) [+ developer field of 2 bytes]
    h = 0x42 | (0x20 if dev_field else 0)
    body += bytes([h, 0, 0]) + struct.pack('<H', 20) + bytes([2, 253, 4, 0x86, 3, 1, 0x02])
    if dev_field: body += bytes([1, 0, 2, 0])
    body += bytes([0x02]) + struct.pack('<I', fit_t) + bytes([70]) + (b'\x07\x07' if dev_field else b'')
    if compressed:  # compressed-timestamp header for local 2 (time offset 5)
        body += bytes([0x80 | (2 << 5) | 5]) + struct.pack('<I', fit_t + 1) + bytes([71]) + (b'\x07\x07' if dev_field else b'')
    # hrv (local 3, global 78): time (0, uint16[5])
    arch, fmt = (1, '>') if big_endian_hrv else (0, '<')
    body += bytes([0x43, 0, arch]) + struct.pack(fmt + 'H', 78) + bytes([1, 0, 10, 0x84])
    vals = list(rr_ms) + [0xFFFF] * ((-len(rr_ms)) % 5)
    for i in range(0, len(vals), 5):
        body += bytes([0x03]) + struct.pack(fmt + '5H', *vals[i:i + 5])
    header = bytes([14, 0x20]) + struct.pack('<H', 2132) + struct.pack('<I', len(body)) + b'.FIT' + b'\x00\x00'
    return header + body + b'\x00\x00'

@test
def history_selection_and_fit_import(b, base):
    "History table: ticked rows can be downloaded / re-cleaned / deleted; Garmin FIT files with HRV data import"
    a = App(b, base); p = a.open()
    ids = [p.evaluate(SESSION, {'n': 60, 'name': f'T{i}'}) for i in range(4)]
    p.evaluate("window.confirm=()=>true; switchTab('history'); openHistoryTable()"); p.wait_for_timeout(500)
    p.check(f'.row-select[data-id="{ids[0]}"]'); p.check(f'.row-select[data-id="{ids[2]}"]'); p.wait_for_timeout(150)
    check(not p.evaluate("document.getElementById('historySelectionBar').hidden") and '2 selected' in p.inner_text('#historySelCount'),
          'ticking rows shows the selection bar with the count')
    with p.expect_download() as dl:
        p.click('#histSelDownload')
    z = zipfile.ZipFile(dl.value.path())
    check(sorted(n.split('_')[0] for n in z.namelist()) == ['T0', 'T2'], f'Download exports exactly the ticked sessions {z.namelist()}')
    p.click('#histSelDelete'); p.wait_for_timeout(600)
    left = sorted(s['filename'] for s in p.evaluate("loadSessions()"))
    check(left == ['T1', 'T3'] and p.evaluate("document.getElementById('historySelectionBar').hidden"), f'Delete removes only the ticked sessions {left}')
    p.click('#selectAllRows'); p.wait_for_timeout(150)
    check('2 selected' in p.inner_text('#historySelCount'), 'header box selects all listed rows')

    import math, time as _t
    rr = [round(820 + 40 * math.sin(i / 4)) for i in range(97)]
    start = 1767225600  # 2026-01-01T00:00:00Z
    files = [('garmin.fit', build_fit(rr, start)),
             ('garmin_be_dev.fit', build_fit(rr, start, big_endian_hrv=True, dev_field=True, compressed=True)),
             ('nosession.fit', build_fit(rr, start, with_session=False)),
             ('nohrv.fit', build_fit([], start))]
    p.evaluate("document.getElementById('toastHost')?.replaceChildren()")
    p.set_input_files('#importRRFile', files=[{'name': n, 'mimeType': 'application/octet-stream', 'buffer': c} for n, c in files])
    p.wait_for_timeout(1500)
    ss = {s['importedFrom']['filename']: s for s in p.evaluate("loadSessions()") if s.get('importedFrom')}
    g = ss.get('garmin.fit')
    check(g and g['rawRRIntervals'] == rr and g['startTime'] == start * 1000 and not g['importedFrom']['startEstimated'],
          'FIT: all 97 intervals (padding 0xFFFF skipped) and the session start time')
    o = ss.get('garmin_be_dev.fit')
    check(o and o['rawRRIntervals'] == rr, 'FIT: big-endian definition, developer fields and compressed timestamps are handled')
    n = ss.get('nosession.fit')
    check(n and n['startTime'] == start * 1000, 'FIT without a session message: start from the first record')
    t = p.evaluate("document.getElementById('toastHost')?.innerText || ''")
    check('nohrv.fit' in t and 'no beat-to-beat' in t, 'FIT without HRV messages is reported with what to enable')
    full = build_fit([800 + i % 7 for i in range(400)], start)
    p.evaluate("document.getElementById('toastHost')?.replaceChildren()")
    p.set_input_files('#importRRFile', files=[{'name': 'cut.fit', 'mimeType': 'application/octet-stream', 'buffer': full[:len(full) * 3 // 4]}])
    p.wait_for_timeout(1200)
    check('TRUNCATED' in p.evaluate("document.getElementById('toastHost')?.innerText || ''"), 'a truncated FIT file imports its data and says it is partial')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def revision_round1(b, base):
    "Reviewer-driven changes: ECG stored and exported; Task-Force pNN50; libraries pinned with Subresource Integrity"
    a = App(b, base); p = a.open(); a.connect(1800)
    p.wait_for_timeout(300)
    for k in range(20): p.evaluate(f"__ble.ecg(73,{k*73})"); p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(40)
    n = p.evaluate("ecgAllV.length")
    check(n >= 1000 and p.evaluate("ecgAllT.every((t,i)=>!i||t>ecgAllT[i-1]) && ecgAllT[0] >= 0"), f'ECG samples after calibration are kept for the whole recording ({n})')
    p.evaluate("autoSaveSession()"); p.wait_for_timeout(500)
    s = p.evaluate("loadSession(currentSessionId).then(s=>({n: s.ecg && s.ecg.v.length, fs: s.ecg && s.ecg.fs}))")
    check(s['n'] == n and s['fs'] == 130, f'ECG stored with the session {s}')
    p.evaluate("document.getElementById('ecgToggle').checked = true")
    dls = []; p.on('download', lambda d: dls.append(d))
    p.evaluate("exportData()"); p.wait_for_timeout(1500)
    names = sorted(d.suggested_filename for d in dls)
    ecg_file = [x for x in dls if x.suggested_filename.endswith('_ecg.csv')]
    body = open(ecg_file[0].path()).read() if ecg_file else ''
    check(ecg_file and 'Time (s),ECG (uV)' in body and body.count('\n') >= n + 5, f'Download with "ECG file" also saves the ECG CSV {names}')
    m = p.evaluate("computeSessionMetrics({rrIntervals:[800,900,880,840,800]})")   # |ΔRR| = 100, 20, 40, 40 → NN50 = 1
    check(abs(m['pnn50'] - 20.0) < 1e-9, f"pNN50 = NN50 / number of NN intervals (1/5 = 20 %) → {m['pnn50']}")
    p.evaluate("ensureJSZip()")   # JSZip is fetched after start-up (idle time) or when a ZIP export needs it
    sri = p.evaluate("[...document.querySelectorAll('script[src^=\"https\"],link[href^=\"https\"][rel=stylesheet]')].map(e=>!!e.integrity && e.crossOrigin==='anonymous')")
    check(len(sri) == 4 and all(sri), f'all CDN libraries carry Subresource Integrity hashes {sri}')
    check(p.evaluate("typeof Plotly!=='undefined' && typeof JSZip!=='undefined' && typeof GridStack!=='undefined'"), 'libraries load with integrity checks enabled')
    check(p.evaluate("liveArtifactCfg().method") == 'percent' and p.evaluate("liveArtifactCfg().percent") == 20, 'default live artifact rule: 20 % of the preceding interval')
    r = p.evaluate("""()=>{ // beats every 0.83 s; notifications every 1 s arrive 40 ms after sending; beats wait in the sensor
        const rr=[], arr=[]; let T=0, send=1.0; const beats=[];
        for (let i=0;i<300;i++){ T+=0.83; beats.push(T); }
        let k=0; while (k<beats.length){ while(k<beats.length && beats[k]<=send){ rr.push(830); arr.push(send+0.04); k++; } send+=1.0; }
        const st = refineBeatTimes(rr, arr); const err = st.map((v,i)=>Math.abs(v-beats[i]));
        const live = arr.map((a,i)=>Math.abs(a-beats[i]));
        return {ref: Math.max(...err), live: Math.max(...live), mono: st.every((v,i)=>!i||v>=st[i-1])}; }""")
    check(r['ref'] < 0.2 and r['live'] > 0.5 and r['mono'], f"envelope alignment removes the in-sensor waiting time (max error {r['ref']*1000:.0f} ms vs {r['live']*1000:.0f} ms)")
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

# ───────────────────────────── Citation message and second review (2026-12) ─────────────────────────────
DOI_URL = 'https://doi.org/10.3390/technologies14120864'
TOAST = "document.getElementById('toastHost')?.innerText || ''"
CITE_OPEN = "document.getElementById('citePanel').classList.contains('active')"

@test
def cite_message_at_startup(b, base):
    "The 'How to cite' message opens at start-up, copies the reference and the BibTeX, and can be switched off"
    a = App(b, base, cite=True); a.ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin=base); p = a.open()
    check(p.evaluate(CITE_OPEN), 'message is shown when the app opens')
    ref = p.inner_text('#citeText')
    check('Castillo-Aguilar' in ref and 'Technologies' in ref and '2026' in ref and '864' in ref and DOI_URL in ref,
          'the reference has authors, journal, year, article number and DOI')
    check(p.get_attribute('#citeDoiLink', 'href') == DOI_URL and p.get_attribute('#citeDoiLink', 'target') == '_blank', 'DOI link opens doi.org in a new tab')
    check(p.evaluate("document.activeElement && document.activeElement.id") == 'citeDoneBtn', 'keyboard focus starts on Continue')
    p.click('#citeCopyBtn'); p.wait_for_timeout(300)
    check(p.evaluate("navigator.clipboard.readText()") == p.evaluate("citationText()"), 'Copy citation puts the reference on the clipboard')
    check(p.inner_text('#citeCopyBtn').strip() == 'Copied!', 'the button confirms the copy')
    p.click('#citeBibBtn'); p.wait_for_timeout(300)
    bib = p.evaluate("navigator.clipboard.readText()")
    check(bib.startswith('@article{CastilloAguilar2026CardioTrace,') and 'technologies14120864' in bib, 'Copy BibTeX puts the BibTeX entry on the clipboard')
    p.click('#citeDoneBtn'); p.wait_for_timeout(200)
    check(not p.evaluate(CITE_OPEN), 'Continue closes the message')
    p.reload(); p.wait_for_timeout(1000)
    check(p.evaluate(CITE_OPEN), 'it opens again on the next start while the box is unticked')
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    check(not p.evaluate(CITE_OPEN), 'Escape closes it')
    p.click('#citeBtn'); p.wait_for_timeout(200)
    check(p.evaluate(CITE_OPEN), 'the ❝ button in the header opens it at any time')
    p.check('#citeHideCheck'); p.click('#citeOverlay', position={'x': 5, 'y': 5}); p.wait_for_timeout(200)
    check(not p.evaluate(CITE_OPEN), 'clicking outside closes it')
    p.reload(); p.wait_for_timeout(1000)
    check(not p.evaluate(CITE_OPEN), '"Don\'t show this at start-up" is remembered')
    p.click('#citeBtn'); p.wait_for_timeout(200)
    check(p.evaluate(CITE_OPEN) and p.is_checked('#citeHideCheck'), 'the ❝ button still opens it, with the box ticked')
    p.uncheck('#citeHideCheck'); p.click('#citeDoneBtn'); p.reload(); p.wait_for_timeout(1000)
    check(p.evaluate(CITE_OPEN), 'unticking the box brings it back at start-up')
    p.click('#citeDoneBtn'); p.wait_for_timeout(200)
    a.connect()
    check(p.evaluate("isConnected"), 'the app works normally after the message is closed')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def cite_message_fits_every_screen(b, base):
    "The citation message fits from 240 px phones to 3440 px monitors without cut-off text or buttons"
    bad = []
    for (w, h) in [(240, 500), (320, 568), (390, 844), (1280, 800), (3440, 1440)]:
        a = App(b, base, w, h, cite=True); p = a.open(600)
        r = p.evaluate("""()=>{ const iw = innerWidth, panel = document.getElementById('citePanel');
            const out = [...panel.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > iw + 1 || r.left < -1); }).length;
            const btns = ['citeCopyBtn', 'citeBibBtn', 'citeDoneBtn', 'citeClose'].map(id => document.getElementById(id).getBoundingClientRect());
            return { out, btnsOk: btns.every(b => b.width > 0 && b.left >= -1 && b.right <= iw + 1) }; }""")
        if r['out'] or not r['btnsOk']: bad.append((f'{w}x{h}', r))
        p.click('#citeDoneBtn'); p.wait_for_timeout(200)
        if p.evaluate(CITE_OPEN): bad.append((f'{w}x{h}', 'Continue not reachable'))
        a.close()
    check(not bad, f'message fits and can be closed at every size {bad[:2]}')

@test
def storage_blocked_by_the_browser(b, base):
    "With site storage blocked (strict privacy settings), the app still starts, shows the message and records"
    a = App(b, base, cite=True)
    a.p.add_init_script("""for (const k of ['localStorage', 'indexedDB']) {
        try { Object.defineProperty(window, k, { get() { throw new DOMException('The operation is insecure.', 'SecurityError'); }, configurable: true }); } catch (e) {} }""")
    p = a.open(1500)
    check(p.evaluate("!!grid"), 'the dashboard initialises (blocked storage used to stop start-up)')
    check(p.evaluate(CITE_OPEN), 'the citation message is shown')
    p.check('#citeHideCheck'); p.click('#citeDoneBtn'); p.wait_for_timeout(200)
    check(not p.evaluate(CITE_OPEN), 'closing it with the box ticked does not fail')
    p.evaluate("setThemeMode('light')"); p.wait_for_timeout(100)
    check(p.evaluate("getThemeMode()") == 'dark', 'changing the theme does not fail (it just is not remembered)')
    p.evaluate("appSettings.calibrationSecs = 1")   # the test settings cannot be pre-stored here: shorten the 8 s default calibration
    a.connect(1800)
    for _ in range(4): p.evaluate("__ble.hr([800],70)"); p.wait_for_timeout(80)
    check(p.evaluate("rrIntervals.length") >= 3, 'recording works')
    for tab in ('history', 'analyze', 'subjects', 'export', 'record'): p.evaluate(f"switchTab('{tab}')"); p.wait_for_timeout(150)
    errs = [e for e in a.errors if 'IndexedDB' not in e and 'insecure' not in e]
    check(not errs, f'no unexpected errors on any tab {errs[:2]}'); a.close()

@test
def settings_import_rejects_bad_files(b, base):
    "Importing a broken or tampered settings file gives a clear message and never stores invalid values"
    d = tempfile.mkdtemp()
    def f(name, text):
        path = os.path.join(d, name); open(path, 'w').write(text); return path
    a = App(b, base); p = a.open()
    for name, text in [('null.json', 'null'), ('array.json', '[1,2]'), ('other.json', '{"app":"Other","settings":{}}'), ('broken.json', '{"app":')]:
        p.evaluate("document.getElementById('toastHost') && (document.getElementById('toastHost').innerHTML='')")
        p.set_input_files('#importSettingsFile', f(name, text)); p.wait_for_timeout(500)
        check('Could not import settings' in p.evaluate(TOAST), f'{name}: clear error message, nothing imported')
    bad = {'app': 'CardioTrace', 'settings': {'age': 'old', 'calibrationSecs': -4, 'appearance': {'accent': 'emerald'}},
           'theme': '<script>', 'gridLayout': 'not a layout'}
    p.set_input_files('#importSettingsFile', f('bad.json', json.dumps(bad))); p.wait_for_timeout(1800)
    r = p.evaluate("({theme: localStorage.getItem('theme'), grid: localStorage.getItem('cardioTraceGridLayout'), age: appSettings.age, cal: appSettings.calibrationSecs, acc: appSettings.appearance.accent})")
    check(r['theme'] != '<script>' and r['grid'] != '"not a layout"', f'an invalid theme or layout is not stored {r}')
    check(isinstance(r['age'], (int, float)) and 10 <= r['age'] <= 100 and r['cal'] >= 1 and r['acc'] == 'emerald',
          f'invalid numbers fall back to defaults, valid parts are kept {r}')
    check(p.evaluate("!!grid") and not a.errors, f'the app starts normally after the import {a.errors[:1]}'); a.close()

@test
def restored_session_event_deletion(b, base):
    "Deleting an event of a restored session removes that event, even when the stored lists are in different orders"
    a = App(b, base); p = a.open()
    sid = p.evaluate("""async()=>{ const rr=[],ts=[]; for(let i=0;i<60;i++){rr.push(800);ts.push(0.8*(i+1));}
        const A={time:5,type:'Stand',annotation:'a',label:'Stand: a'}, B={time:20,type:'Note',annotation:'b',label:'Note: b'};
        return await saveSession({startTime:Date.now(),filename:'ev',rrIntervals:rr,timestamps:ts,rawRRIntervals:rr,rawTimestamps:ts,
            eventMarkers:[A,B], annotations:[{...B},{...A}], tags:[], avgRR:800, rmssd:0}); }""")
    p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(800)
    p.click('#timestampBtn'); p.wait_for_timeout(450)        # the Events drawer of the saved session
    first = p.inner_text('#annotationsList .annotation-item')
    p.click('#annotationsList .annotation-delete'); p.wait_for_timeout(300)
    left = p.evaluate("eventMarkers.map(e=>e.type)")
    gone = 'Note' if 'Note' in first else 'Stand'
    check(gone not in left and len(left) == 1, f'the deleted event ({gone}) is the one removed from the plot and exports ({left})')
    check(p.evaluate("sessionAnnotations.length") == 1, 'the list shows one event left')
    p.evaluate(f"restoreSession(987654321)"); p.wait_for_timeout(400)
    check('no longer exists' in p.evaluate(TOAST), 'opening a session that was deleted elsewhere shows a message instead of failing silently')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def stored_session_with_missing_fields(b, base):
    "Sessions saved by older versions or edited by hand (missing arrays, a 0 ms value) open, export and summarise"
    a = App(b, base); p = a.open()
    r = p.evaluate("""async()=>{ const sid = await saveSession({startTime:Date.now(),filename:'old',rrIntervals:[0,800,810,790,805,800,812,795],eventMarkers:undefined});
        await restoreSession(sid); await new Promise(r=>setTimeout(r,500));
        const s = await loadSession(sid); const m = computeSessionMetrics(s);
        let csv = ''; try { csv = storedSessionCSV({...s, timestamps: [1,2]}); } catch (e) { csv = 'ERR ' + e.message; }
        return { hr: m.mean_hr, ok: Object.values(m).every(Number.isFinite), csv: csv.slice(0, 3), n: rrIntervals.length }; }""")
    check(r['ok'] and r['hr'] < 100, f"metrics stay finite with a 0 ms value (mean HR {r['hr']:.0f} bpm)")
    check(not r['csv'].startswith('ERR'), f"a session with fewer times than intervals still exports ({r['csv']})")
    check(r['n'] >= 6, f"the session opens ({r['n']} beats)")
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()


@test
def ecg_store_migration(b, base):
    "Sessions stored by version 6 (ECG inside the session record) keep their ECG after the database upgrade"
    a = App(b, base); p = a.p
    p.goto(base + '/tests/README.md')                     # same origin, app not running: build a version-6 database
    p.evaluate("""() => new Promise((res, rej) => { const r = indexedDB.open('PolarH10Monitor', 6);
        r.onupgradeneeded = () => { const d = r.result;
            const s = d.createObjectStore('sessions', { keyPath: 'id', autoIncrement: true });
            s.createIndex('timestamp', 'timestamp', { unique: false }); s.createIndex('tags', 'tags', { unique: false, multiEntry: true });
            d.createObjectStore('subjects', { keyPath: 'id', autoIncrement: true }).createIndex('name', 'name', { unique: false });
            d.createObjectStore('protocols', { keyPath: 'id', autoIncrement: true }).createIndex('name', 'name', { unique: false }); };
        r.onsuccess = () => { const d = r.result, tx = d.transaction('sessions', 'readwrite'), st = tx.objectStore('sessions');
            const rr = Array.from({length: 120}, (_, i) => 800 + (i % 7) * 10), ts = rr.map((_, i) => 0.8 * (i + 1));
            const m = 150000, t = new Float64Array(m), v = new Int32Array(m); for (let i = 0; i < m; i++) { t[i] = i / 130; v[i] = i % 977; }
            const base = { timestamp: 1, date: '2026-01-02T10:00:00Z', startTime: Date.parse('2026-01-02T10:00:00Z'), duration: 96, rrIntervals: rr, timestamps: ts,
                rawRRIntervals: rr, rawTimestamps: ts, eventMarkers: [], annotations: [], tags: ['old'], stats: { samples: 120 }, sri: 0 };
            st.add({ ...base, filename: 'with-ecg', ecg: { fs: 130, t, v } }); st.add({ ...base, filename: 'no-ecg', ecg: null });
            tx.oncomplete = () => { d.close(); res(); }; tx.onerror = () => rej(tx.error); }; })""")
    p.goto(base + '/index.html'); p.wait_for_timeout(1500)
    r = p.evaluate("""async () => { const all = await loadSessions(); const w = all.find(s => s.filename === 'with-ecg'), n = all.find(s => s.filename === 'no-ecg');
        const full = await loadSession(w.id), e = full.ecg;
        let same = e && e.v.length === 150000; for (let i = 0; same && i < e.v.length; i += 997) same = e.v[i] === i % 977 && Math.abs(e.t[i] - i / 130) < 1e-12;
        return { version: db.version, inline: all.filter(s => s.ecg).length, info: w.ecgInfo, noInfo: n.ecgInfo, same, noEcg: (await loadSession(n.id)).ecg }; }""")
    check(r['version'] == 7 and r['inline'] == 0, f"database upgraded to version 7, no ECG left inside session records ({r['version']}, {r['inline']})")
    check(r['info'] == {'fs': 130, 'n': 150000} and r['noInfo'] is None, f"ECG size recorded with the session {r['info']}")
    check(r['same'] and r['noEcg'] is None, 'the ECG read back after the upgrade is identical, sample by sample')
    sid = p.evaluate("loadSessions().then(s => s.find(x => x.filename === 'with-ecg').id)")
    p.evaluate(f"deleteSession({sid})")
    left = p.evaluate("new Promise(r => { const q = db.transaction('ecg').objectStore('ecg').count(); q.onsuccess = () => r(q.result); })")
    check(left == 0, f'deleting a session also deletes its ECG blocks ({left} left)')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

# ───────────────────────────── Interface refresh (2026-12) ─────────────────────────────
@test
def ui_refresh_navigation(b, base):
    "Compact top bar; tabs are an ARIA tablist driven by the keyboard; icon buttons are named; no all-caps labels"
    a = App(b, base, 1280, 800); p = a.open()
    h = p.evaluate("document.querySelector('.topbar').getBoundingClientRect().height")
    check(h <= 72, f'the top bar is compact ({h:.0f} px)')
    check(p.get_attribute('#tabBar', 'role') == 'tablist' and p.evaluate("[...document.querySelectorAll('.tab-btn')].every(t => t.getAttribute('role') === 'tab' && t.getAttribute('aria-controls'))"),
          'tabs are a tablist of tabs that name their panels')
    p.focus('.tab-btn[data-tab="record"]'); p.keyboard.press('ArrowRight'); p.wait_for_timeout(150)
    check(p.evaluate("currentTab") == 'history' and p.evaluate("document.activeElement.dataset.tab") == 'history'
          and p.get_attribute('.tab-btn[data-tab="history"]', 'aria-selected') == 'true', 'ArrowRight moves to and opens History')
    p.keyboard.press('End'); p.wait_for_timeout(150)
    check(p.evaluate("currentTab") == 'export' and p.evaluate("[...document.querySelectorAll('.tab-btn')].filter(t => t.tabIndex === 0).length") == 1,
          'End opens Export; only the active tab is in the Tab order')
    p.keyboard.press('Home'); p.wait_for_timeout(150)
    check(p.evaluate("currentTab") == 'record', 'Home returns to Record')
    unnamed = p.evaluate("[...document.querySelectorAll('.topbar button')].filter(b => !(b.getAttribute('aria-label') || b.innerText.trim())).map(b => b.id)")
    check(not unnamed, f'every top-bar button has an accessible name {unnamed}')
    caps = p.evaluate("[...document.querySelectorAll('.btn, .section-title, .stat-label, .tab-btn, .chart-title, .session-stat-label')].filter(e => getComputedStyle(e).textTransform === 'uppercase').length")
    check(caps == 0, f'labels and buttons are not forced to all caps ({caps})')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def ui_refresh_record_layout(b, base):
    "Record tab: the session strip holds status, clock, actions and context; numbers and plots are visible without scrolling"
    a = App(b, base, 1440, 900); p = a.open()
    inside = p.evaluate("['status','recordingTimer','connectBtn','timestampBtn','changeSubjectBtn','changeProtocolBtn','tagInput'].filter(id => !document.getElementById(id).closest('.session-strip'))")
    check(not inside, f'status, clock, main actions, subject, protocol and tags are in the session strip {inside}')
    sid = p.evaluate(SESSION, {'n': 700, 'name': 'Layout'})
    p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(900)
    r = p.evaluate("({stats: document.querySelector('.stats-grid').getBoundingClientRect().top, grid: document.getElementById('chartsGrid').getBoundingClientRect().top})")
    check(r['stats'] < 600 and r['grid'] < 900, f"numbers and the first plots are above the fold at 1440×900 {r}")
    p.click('#cinemaToggle'); p.wait_for_timeout(200)
    check(p.evaluate("getComputedStyle(document.getElementById('controlsPanel')).display") == 'none' and p.get_attribute('#cinemaToggle', 'aria-pressed') == 'true',
          'Cinema hides the whole control area and says it is on')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def ui_refresh_states(b, base):
    "Empty states lead somewhere; the events of a saved session can be reviewed; toasts never block a drawer"
    a = App(b, base); p = a.open()
    p.evaluate("switchTab('history')"); p.wait_for_timeout(300)
    t = p.inner_text('#historyContent')
    check('No sessions yet' in t and p.locator('#historyContent [data-empty-act="import"]').count() == 1 and p.locator('#historyContent [data-empty-act="record"]').count() == 1,
          'History with no sessions explains it and offers Import and Record')
    p.click('#historyContent [data-empty-act="record"]'); p.wait_for_timeout(200)
    check(p.evaluate("currentTab") == 'record', 'the Record action opens the Record tab')
    p.evaluate(SESSION, {'n': 60, 'name': 'Tagged', 'tags': ['rest']}); p.evaluate("updateHistoryBadge()"); p.wait_for_timeout(200)
    p.evaluate("switchTab('history')"); p.wait_for_timeout(300)
    p.fill('#historySearch', 'nothing-matches-this'); p.dispatch_event('#historySearch', 'input'); p.wait_for_timeout(400)
    check('No sessions match' in p.inner_text('#historyContent'), 'a search that matches nothing says so')
    p.click('#historyContent [data-empty-act="clear"]'); p.wait_for_timeout(400)
    check(p.input_value('#historySearch') == '' and 'Tagged' in p.inner_text('#historyContent'), 'Clear filters brings the sessions back')
    p.evaluate("switchTab('subjects')"); p.wait_for_timeout(300)
    check(p.locator('#subjectsContent [data-empty-act="add-subject"]').count() == 1, 'Subjects with none offers to add one')
    p.evaluate("switchTab('record')")
    p.evaluate("notify('Persistent problem for this test', 'error', { persist: true })")
    p.click('#citeBtn'); p.wait_for_timeout(450)
    p.click('#citeDoneBtn', timeout=3000); p.wait_for_timeout(200)
    check(not p.evaluate("document.getElementById('citePanel').classList.contains('active')"), 'a persistent toast does not block the buttons of an open drawer')
    sid = p.evaluate("""async()=>{ const rr=[],ts=[]; for(let i=0;i<60;i++){rr.push(800);ts.push(0.8*(i+1));}
        return await saveSession({startTime:Date.now(),filename:'ev2',rrIntervals:rr,timestamps:ts,rawRRIntervals:rr,rawTimestamps:ts,
            eventMarkers:[{time:5,type:'Stand'}], annotations:[{time:5,type:'Stand'}], tags:[], avgRR:800, rmssd:0}); }""")
    p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(700)
    check(not p.evaluate("document.getElementById('timestampBtn').disabled") and 'Events' in p.inner_text('#timestampBtn'), 'a saved session offers its Events')
    p.click('#timestampBtn'); p.wait_for_timeout(450)
    check(p.evaluate("document.getElementById('eventTypePanel').classList.contains('event-panel--review')")
          and not p.is_visible('#eventTypeSelector') and p.is_visible('#annotationsList .annotation-item'),
          'the Events drawer of a saved session lists its events and cannot add new ones')
    p.keyboard.press('Escape'); p.wait_for_timeout(300)
    p.click('#sessionBanner [data-act="close"]'); p.wait_for_timeout(300)
    check(p.evaluate("document.getElementById('timestampBtn').disabled"), 'closing the saved session disables Events again')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def responsive_review_phones(b, base):
    "Phones: Analyze drops its empty state once sessions exist; Export keeps its list visible; long names stay on screen"
    a = App(b, base, 320, 640); p = a.open()
    p.evaluate("switchTab('analyze')"); p.wait_for_timeout(400)
    check(p.locator('#analyzeChartRMSSD .history-empty').count() == 1, 'Analyze with no sessions shows its empty state')
    p.evaluate("saveSubject({name: 'Participant with a fairly long display name that keeps going', code: 'P-LONG'})")
    for i in range(3): p.evaluate(SESSION, {'n': 200 + 50 * i, 'name': f'Phone {i}'})
    p.evaluate("updateHistoryBadge()"); p.evaluate("switchTab('record')"); p.evaluate("switchTab('analyze')"); p.wait_for_timeout(900)
    check(p.locator('#analyzeChartRMSSD .history-empty').count() == 0 and p.locator('#analyzeChartRMSSD .main-svg').count() > 0,
          'once sessions exist the plot replaces the empty state (no stale message on top)')
    check(p.evaluate("document.documentElement.scrollWidth <= innerWidth"), 'Analyze with a long subject name does not scroll sideways at 320 px')
    p.evaluate("switchTab('export')"); p.wait_for_timeout(700)
    rows = p.evaluate("[...document.querySelectorAll('#exportSessionList .export-session-row')].map(r => r.getBoundingClientRect().height)")
    check(len(rows) == 3 and min(rows) > 20, f'the Export list shows its 3 sessions at 320 px {rows}')
    box = p.evaluate("(() => { const l = document.getElementById('exportSessionList').getBoundingClientRect(); return l.height; })()")
    check(box > 120, f'the Export list is not squeezed by the stacked actions ({box:.0f} px)')
    p.set_viewport_size({'width': 240, 'height': 500}); p.wait_for_timeout(300)
    hit = p.evaluate("(() => { const b = document.getElementById('citeBtn').getBoundingClientRect(); const h = document.elementFromPoint(b.left + b.width/2, b.top + b.height/2); return !!h && (h.id === 'citeBtn' || !!h.closest('#citeBtn')); })()")
    check(hit, 'at 240 px the app name never covers the top-bar buttons')
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

@test
def ui_alignment_and_contrast(b, base):
    "Record blocks line up without gaps; every accent is legible in both themes; Escape closes any drawer; HR plot follows the data"
    a = App(b, base, 1440, 900); p = a.open()
    r = p.evaluate("""() => { const R = s => document.querySelector(s).getBoundingClientRect();
        const c = document.querySelector('#chartsGrid .grid-stack-item-content').getBoundingClientRect();
        return { strip: R('.session-strip').height, exp: R('.export-card').height, stripTop: R('.session-strip').top, expTop: R('.export-card').top,
                 statsL: R('.stats-grid').left, statsB: R('.stats-grid').bottom, chartL: c.left, chartT: c.top, bannerL: R('#sessionBanner').left }; }""")
    check(abs(r['strip'] - r['exp']) < 1 and abs(r['stripTop'] - r['expTop']) < 1, f"session strip and export card share top and height {r['strip']:.0f}/{r['exp']:.0f}")
    check(abs(r['chartL'] - r['statsL']) < 1 and abs(r['chartL'] - r['bannerL']) < 1, f"plot cards start on the same edge as the other blocks {r['chartL']:.0f}/{r['statsL']:.0f}")
    check(abs((r['chartT'] - r['statsB']) - 16) < 1.5, f"16 px between the numbers and the plots ({r['chartT'] - r['statsB']:.1f})")
    nat = p.evaluate("""() => { const c = document.getElementById('controlsPanel'); c.style.alignItems = 'start';
        const h = [...c.querySelectorAll(':scope > .control-section')].map(e => e.getBoundingClientRect().height); c.style.alignItems = ''; return h; }""")
    check(abs(nat[0] - nat[1]) <= 24, f'the two cards are close in height on their own, so stretching leaves no visible gap {nat}')
    bad = p.evaluate("""() => {
        const cv = document.createElement('canvas'); cv.width = cv.height = 1; const cx = cv.getContext('2d', {willReadFrequently: true});
        const rgb = s => { cx.clearRect(0,0,1,1); cx.fillStyle = '#000'; cx.fillStyle = s; cx.fillRect(0,0,1,1); return [...cx.getImageData(0,0,1,1).data].slice(0,3); };
        const v = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
        const out = [];
        for (const theme of ['dark', 'light']) for (const acc of Object.keys(ACCENT_PRESETS)) {
            appSettings.appearance.accent = acc; applyAppearance(); setThemeMode(theme);
            const btn = document.getElementById('connectBtn'), cs = getComputedStyle(btn);
            const onFill = contrastRatio(rgb(cs.color), rgb(cs.backgroundColor));
            const ink = rgb(v('--accent-ink')), inkMin = Math.min(...['--surface-1', '--surface-2', '--bg-primary'].map(n => contrastRatio(ink, rgb(v(n)))));
            const line = contrastRatio(rgb(getComputedStyle(document.querySelector('.tab-btn.is-active'), '::after').backgroundColor), rgb(v('--bg-primary')));
            if (onFill < 4.5 || inkMin < 4.5 || line < 3) out.push(`${theme}/${acc} button ${onFill.toFixed(2)} ink ${inkMin.toFixed(2)} tab ${line.toFixed(2)}`);
        }
        appSettings.appearance.accent = 'indigo'; applyAppearance(); setThemeMode('dark');
        return out; }""")
    check(not bad, f'7 accents × 2 themes: button text ≥ 4.5:1, accent text ≥ 4.5:1 on every surface, active-tab mark ≥ 3:1 {bad[:3]}')
    p.click('#settingsBtn'); p.wait_for_timeout(400); p.keyboard.press('Escape'); p.wait_for_timeout(400)
    check(not p.evaluate("document.getElementById('settingsPanel').classList.contains('active')"), 'Escape closes Settings (and any other open drawer)')
    sid = p.evaluate(SESSION, {'n': 300, 'name': 'Flat'}); p.evaluate(f"restoreSession({sid})"); p.wait_for_timeout(900)
    hr = p.evaluate("(() => { const l = document.getElementById('hrChart').layout; return { r: l.yaxis.range, n: (l.annotations || []).length }; })()")
    check(hr['r'][0] > 40 and hr['r'][1] < 120 and hr['n'] <= 2, f"the heart-rate axis follows the data (75 bpm), not 0–220, and zone names do not pile up {hr}")
    check(not a.errors, f'no errors {a.errors[:1]}'); a.close()

def main():
    if not os.path.isdir(NM):
        sys.exit('Run `npm install` inside tests/ first (test-only copies of Plotly, GridStack and JSZip).')
    srv, base = serve(); failed = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for fn in TESTS:
            print(f'\n{fn.__name__}: {fn.__doc__}')
            try: fn(b, base)
            except Exception: print('  FAIL (exception)'); traceback.print_exc(); RESULTS.append((False, fn.__name__))
        b.close()
    passed = sum(1 for ok, _ in RESULTS if ok); failed = len(RESULTS) - passed
    print(f'\n{passed}/{len(RESULTS)} checks passed in {len(TESTS)} tests'); sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
