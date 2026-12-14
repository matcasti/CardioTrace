#!/usr/bin/env node
// CardioTrace unit and edge-case tests for the pure functions of engine.js (parsers, artifact filters, metrics,
// exports, settings). No browser and no dependencies: engine.js is loaded into a Node `vm` context with a
// permissive DOM stand-in, so its functions can be called directly.
//
//   node tests/unit_tests.mjs          # exit code 0 = all checks passed
//
// The browser tests (run_tests.py) cover the interface, Bluetooth and storage; these tests hammer the numerical
// and parsing code with malformed, extreme and random input, which is cheap to do outside a browser.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

// ── Load engine.js ──────────────────────────────────────────────────────────
// Any DOM lookup returns a "do-anything" object: property reads, calls and `new` all succeed, so the top-level
// wiring of engine.js runs without a page. Only the pure functions are exercised.
function anything() {
    const store = {};
    const fn = function () {};
    const p = new Proxy(fn, {
        get(_, k) {
            if (k === Symbol.toPrimitive) return () => '';
            if (k === 'then') return undefined;                 // not a thenable: `await anything()` resolves
            if (k === Symbol.iterator) return function* () {};
            if (k === 'length') return 0;
            if (k === 'checked' || k === 'disabled' || k === 'hidden') return false;
            if (k === 'value' || k === 'textContent' || k === 'innerHTML') return '';
            if (!(k in store)) store[k] = anything();
            return store[k];
        },
        set(_, k, v) { store[k] = v; return true; },
        apply() { return p; },
        construct() { return p; },
        has() { return true; }
    });
    return p;
}

function loadEngine() {
    const storage = new Map();
    const ctx = {
        console: { log() {}, info() {}, warn() {}, error() {} },
        document: anything(), navigator: { userAgent: 'node' },
        localStorage: {
            getItem: k => (storage.has(k) ? storage.get(k) : null),
            setItem: (k, v) => storage.set(k, String(v)),
            removeItem: k => storage.delete(k)
        },
        setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
        requestAnimationFrame: () => 0, cancelAnimationFrame() {},
        matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
        indexedDB: { open() { throw new Error('no IndexedDB in unit tests'); } },
        Plotly: anything(), GridStack: anything(), JSZip: anything(), getComputedStyle: () => anything(),
        ResizeObserver: function () { return anything(); }, MutationObserver: function () { return anything(); },
        BroadcastChannel: function () { return anything(); },
        TextDecoder, TextEncoder, DataView, URL, Blob, performance, structuredClone, Intl, queueMicrotask,
        addEventListener() {}, removeEventListener() {}, innerWidth: 1280, innerHeight: 900, devicePixelRatio: 1,
        alert() {}, confirm: () => true, prompt: () => null, Event: class {}, CustomEvent: class {},
        location: { href: 'http://localhost/', reload() {} }, isSecureContext: true, screen: { width: 1280, height: 900 }
    };
    ctx.window = ctx; ctx.self = ctx; ctx.globalThis = ctx;
    vm.createContext(ctx);
    vm.runInContext(fs.readFileSync(path.join(ROOT, 'engine.js'), 'utf8'), ctx, { filename: 'engine.js' });
    // Top-level let/const of the script are reachable from later scripts in the same context
    ctx.__eval = code => vm.runInContext(code, ctx);
    ctx.__storage = storage;
    return ctx;
}

const E = loadEngine();

// ── Tiny test runner ────────────────────────────────────────────────────────
let passed = 0, failed = 0;
const check = (cond, msg) => {
    if (cond) { passed++; console.log('  PASS ' + msg); } else { failed++; console.log('  FAIL ' + msg); }
    return !!cond;
};
const section = name => console.log('\n' + name);
const finite = a => Array.from(a).every(Number.isFinite);
const throwsMsg = (f) => { try { f(); return null; } catch (e) { return e; } };

// Deterministic pseudo-random numbers (the same inputs on every run)
let seed = 20261214;
const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
const synthRR = (n, base = 850) => Array.from({ length: n }, (_, i) =>
    base + 40 * Math.sin(2 * Math.PI * 0.1 * i * 0.85) + 25 * Math.sin(2 * Math.PI * 0.25 * i * 0.85) + (rnd() - 0.5) * 20);
const cumTimes = rr => { let t = 0; return rr.map(v => (t += v / 1000)); };

const METHODS = [
    { method: 'delta', deltaMs: 300 }, { method: 'percent', percent: 20 },
    { method: 'median', level: 'medium' }, { method: 'median', level: 'medium', centered: true },
    { method: 'lipponen', iterative: true }
];

// ═════════════════════════════════════════════════════════════════════════════
section('Citation (start-up message)');
{
    const txt = E.citationText();
    check(txt.startsWith('Castillo-Aguilar, M.; Mabe-Castro, D.; Viscor, G.; Núñez-Espinosa, C. CardioTrace:'), 'citation lists the four authors in MDPI style');
    check(txt.includes('Technologies 2026, 14, 864.'), 'citation has journal, year, volume and article number');
    check(txt.endsWith('https://doi.org/10.3390/technologies14120864'), 'citation ends with the DOI link');
    const bib = E.citationBibTeX();
    check(/^@article\{CastilloAguilar2026CardioTrace,/.test(bib) && bib.trim().endsWith('}'), 'BibTeX entry is well formed');
    const opens = (bib.match(/\{/g) || []).length, closes = (bib.match(/\}/g) || []).length;
    check(opens === closes, `BibTeX braces are balanced (${opens}/${closes})`);
    for (const f of ['author', 'title', 'journal', 'year', 'volume', 'number', 'pages', 'doi'])
        check(new RegExp(`^\\s+${f}\\s+= \\{`, 'm').test(bib), `BibTeX has field "${f}"`);
    check(bib.includes('doi     = {10.3390/technologies14120864}'), 'BibTeX DOI matches the article');
    E.__storage.delete('cardioTraceCiteHidden');
    check(E.citeHiddenAtStartup() === false, 'start-up message shown by default');
    E.setCiteHiddenAtStartup(true);
    check(E.citeHiddenAtStartup() === true && E.__storage.get('cardioTraceCiteHidden') === '1', '"Don\'t show at start-up" is remembered');
    E.setCiteHiddenAtStartup(false);
    check(E.citeHiddenAtStartup() === false && !E.__storage.has('cardioTraceCiteHidden'), 'and can be switched back on');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Artifact filter — malformed values never reach the clean series');
{
    const step = (rr, ref) => E.rrFilterStep(rr, 1, ref, [], { method: 'delta', deltaMs: 300 });
    check(step(NaN, null).length === 0, 'NaN is rejected as the first beat (it used to pass the range test)');
    check(step('800', null).length === 0, 'a numeric string is not accepted as a beat');
    check(step(undefined, null).length === 0 && step(null, null).length === 0, 'null / undefined rejected');
    check(step(Infinity, null).length === 0 && step(-800, null).length === 0 && step(0, null).length === 0, '±∞, negative and 0 rejected');
    check(step(249.9, null).length === 0 && step(2000.1, null).length === 0, 'just outside 250–2000 ms rejected');
    check(step(250, null).length === 1 && step(2000, null).length === 1, 'range limits are inclusive');
    check(E.rrFilterStep(800, NaN, null, [], { method: 'delta', deltaMs: 300 }).length === 0, 'a beat without a valid time is rejected');

    const bads = [NaN, Infinity, -Infinity, 0, -800, null, undefined, '', '800', 'abc', 1e9, 1e-9];
    for (const cfg of METHODS) for (const correction of ['remove', 'interpolate']) {
        const c = { ...cfg, correction };
        const name = `${cfg.method}${cfg.centered ? ' (centred)' : ''}/${correction}`;
        const raw = synthRR(80);
        for (let k = 0; k < bads.length; k++) raw[3 + k * 6] = bads[k];
        const r = E.applyArtifactCorrection(raw, null, c);
        check(finite(r.rr) && finite(r.times) && r.rr.every(v => typeof v === 'number' && v > 0),
            `${name}: only positive finite numbers in the clean series with NaN / ∞ / 0 / null / strings in the input`);
        check(r.times.every((t, i) => !i || t >= r.times[i - 1]), `${name}: clean times are non-decreasing`);
        check(r.rr.length === r.times.length, `${name}: one time per clean beat`);
        const first = E.applyArtifactCorrection([NaN, ...synthRR(40)], null, c);
        check(finite(first.rr) && first.rr.length > 0, `${name}: a NaN first beat does not poison the reference`);
    }
    // Numeric strings (hand-edited JSON) are read as numbers, not concatenated
    const strRR = synthRR(60).map(String);
    for (const cfg of METHODS) {
        const r = E.applyArtifactCorrection(strRR, null, { ...cfg, correction: 'remove' });
        check(r.rr.length > 50 && r.rr.every(v => typeof v === 'number'), `${cfg.method}${cfg.centered ? ' (centred)' : ''}: numeric strings are read as numbers`);
    }
    // cleanRRData (old-format sessions and imports) goes through the same step
    const c2 = E.cleanRRData([NaN, 800, 810, 805, 790, 800, 812], [1, 2, 3, 4, 5, 6, 7], { method: 'percent', percent: 20 });
    check(c2.rr.length === 6 && finite(c2.rr), 'cleanRRData drops a leading NaN and keeps the rest');
    const c3 = E.cleanRRData([800, 810, 790, 805], []);
    check(c3.rr.length === 4 && c3.times.every((t, i) => Math.abs(t - [0.8, 1.61, 2.4, 3.205][i]) < 1e-9), 'an old session without beat times is rebuilt from the RR sum (it used to come back empty)');
    check(E.cleanRRData(undefined, undefined).rr.length === 0, 'cleanRRData with nothing does not throw');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Artifact filter — behaviour on short, constant and extreme series');
{
    for (const cfg of METHODS) for (const correction of ['remove', 'interpolate']) {
        const c = { ...cfg, correction };
        const name = `${cfg.method}${cfg.centered ? ' (centred)' : ''}/${correction}`;
        for (const [label, raw] of [['empty', []], ['1 beat', [800]], ['2 beats', [800, 805]], ['constant', Array(200).fill(800)],
                                     ['all out of range', Array(30).fill(3000)], ['alternating 400/1600', Array.from({ length: 40 }, (_, i) => (i % 2 ? 400 : 1600))]]) {
            const e = throwsMsg(() => E.applyArtifactCorrection(raw, null, c));
            check(!e, `${name}: ${label} does not throw${e ? ' (' + e.message + ')' : ''}`);
        }
        const r = E.applyArtifactCorrection(Array(200).fill(800), null, c);
        check(r.rr.length === 200 && r.flagged.length === 0, `${name}: a constant series is left untouched`);
    }
    // A single ectopic pair in a clean series is flagged by every method
    const raw = synthRR(300); raw[150] = raw[149] * 0.6; raw[151] = raw[149] * 1.4;
    for (const cfg of METHODS) {
        const r = E.applyArtifactCorrection(raw, null, { ...cfg, correction: 'remove' });
        check(r.flagged.includes(150) || r.flagged.includes(151), `${cfg.method}${cfg.centered ? ' (centred)' : ''}: an injected ectopic pair is flagged`);
        check(r.flagged.length < 15, `${cfg.method}${cfg.centered ? ' (centred)' : ''}: and few clean beats are lost (${r.flagged.length} flagged)`);
    }
    // Interpolation keeps the number of beats and the recording length
    for (const cfg of METHODS.filter(m => m.method !== 'lipponen')) {
        const r = E.applyArtifactCorrection(raw, null, { ...cfg, correction: 'interpolate' });
        check(r.rr.length === raw.length, `${cfg.method}${cfg.centered ? ' (centred)' : ''}: interpolation keeps one value per beat`);
    }
    // Inconsistent stored times are rebuilt instead of producing NaN
    const t = cumTimes(raw); t[10] = NaN; t[20] = t[19] - 5;
    const r = E.applyArtifactCorrection(raw, t, { method: 'percent', percent: 20, correction: 'remove' });
    check(finite(r.times) && r.times.every((v, i) => !i || v >= r.times[i - 1]), 'NaN / decreasing stored times are rebuilt from the RR sum');
    // Large series stays fast (automatic method)
    const big = synthRR(30000);
    const t0 = performance.now();
    E.applyArtifactCorrection(big, null, { method: 'lipponen', iterative: true, correction: 'interpolate' });
    const ms = performance.now() - t0;
    check(ms < 4000, `automatic correction of 30 000 beats in ${Math.round(ms)} ms`);
}

// ═════════════════════════════════════════════════════════════════════════════
section('Beat timing');
{
    const t = E.packetBeatTimes([800, 820, 790], 10, 0);
    check(Math.abs(t[2] - 10) < 1e-9 && Math.abs(t[1] - 9.21) < 1e-9 && Math.abs(t[0] - 8.39) < 1e-9, 'last beat at arrival, earlier beats by cumulative RR');
    const t2 = E.packetBeatTimes([800, 800, 800], 1, 0.9);
    check(t2.every(v => v >= 0.9) && t2.every((v, i) => !i || v >= t2[i - 1]), 'times never go before the previous beat');
    const t3 = E.packetBeatTimes([1500, 1500], 0.5, -3);
    check(t3.every(v => v >= 0), 'times never go below 0 (beats that ended during calibration)');
    check(E.packetBeatTimes([], 5, 0).length === 0, 'empty notification → no times');
    check(E.refineBeatTimes([800], [1]) === null && E.refineBeatTimes([800, 800], [1]) === null, 'refineBeatTimes refuses too-short or mismatched input');
    const rr = Array(200).fill(800), arr = cumTimes(rr).map(v => v + 0.3 + rnd() * 0.5);
    const ref = E.refineBeatTimes(rr, arr);
    check(ref && finite(ref) && ref.every((v, i) => !i || v >= ref[i - 1]), 'refined times are finite and non-decreasing with jittered arrivals');
    const rrBad = rr.slice(); rrBad[50] = NaN; rrBad[60] = -1;
    const ref2 = E.refineBeatTimes(rrBad, arr);
    check(ref2 && finite(ref2), 'refined times stay finite with invalid intervals in the stream');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Metrics');
{
    check(E.computeSessionMetrics({ rrIntervals: [] }) === null, 'no metrics for an empty session');
    const one = E.computeSessionMetrics({ rrIntervals: [800] });
    check(one && one.sdnn === 0 && one.rmssd === 0 && one.pnn50 === 0 && one.mean_hr === 75, 'one beat: zero variability, HR from that beat');
    const z = E.computeSessionMetrics({ rrIntervals: [0, 800, 800] });
    check(z && Object.values(z).every(v => Number.isFinite(v)), 'a 0 ms value does not make the mean HR infinite');
    const k = E.computeSessionMetrics({ rrIntervals: [800, 900, 800, 900] });
    check(Math.abs(k.rmssd - 100) < 1e-9 && Math.abs(k.mean_rr - 850) < 1e-9, 'RMSSD and mean RR on a hand-computed series');
    check(Math.abs(k.sdnn - Math.sqrt(10000 / 3)) < 1e-9, 'SDNN is the sample standard deviation (n − 1)');
    check(Math.abs(k.pnn50 - 75) < 1e-9, 'pNN50 = NN50 / number of NN intervals (Task Force)');
    const big = E.computeSessionMetrics({ rrIntervals: Array(300000).fill(800) });
    check(big && big.n === 300000, 'no stack overflow on 300 000 beats');
    const dq = E.computeSessionMetrics({ rrIntervals: [800, 800], rawRRIntervals: [800, 800, 3000, 800] });
    check(dq.dq === 50, 'data quality is clean / raw');

    check(E.computePoincareStats([]) === null && E.computePoincareStats([800]) === null, 'Poincaré needs two beats');
    const p2 = E.computePoincareStats([800, 800]);
    check(p2 && Object.values(p2).every(Number.isFinite), 'Poincaré on two identical beats is finite');
    const pc = E.computePoincareStats(Array(100).fill(800));
    check(pc.sd1 === 0 && pc.sd2 === 0 && pc.ratio === 0, 'Poincaré of a constant series is zero, ratio 0 (no division by zero)');

    check(E.calculateSRI(Array(49).fill(800), Array(49).fill(0)) === null, 'SRI needs at least 50 beats');
    const sc = E.calculateSRI(Array(120).fill(800), cumTimes(Array(120).fill(800)));
    check(sc && Number.isFinite(sc.score) && sc.score >= 0 && sc.score <= 100, `SRI of a constant series is a finite score (${sc && sc.score})`);
    const sr = E.calculateSRI(synthRR(400), cumTimes(synthRR(400)));
    check(sr && sr.score >= 0 && sr.score <= 100 && Number.isFinite(sr.components.lfhf), 'SRI stays within 0–100 on a realistic series');

    check(E.computeMorletCWT([800, 800, 800]) === null, 'wavelet spectrum: too few beats → null, not an error');
    const cw = E.computeMorletCWT(Array(200).fill(800));
    check(cw && cw.lfhfRatio === 0 && Number.isFinite(cw.totalPow), 'wavelet spectrum of a constant series: no power, LF/HF 0');
    const cw2 = E.computeMorletCWT(synthRR(500));
    check(cw2 && cw2.lfhfRatio > 0 && Number.isFinite(cw2.lfhfRatio) && cw2.scalogram.every(r => finite(r)), 'wavelet spectrum finite on a realistic series');
    // A pure 0.1 Hz (LF) oscillation puts most power in LF, a pure 0.25 Hz one in HF
    const tone = (f) => { const out = []; let t = 0; for (let i = 0; i < 600; i++) { const v = 850 + 50 * Math.sin(2 * Math.PI * f * t); out.push(v); t += v / 1000; } return out; };
    const lf = E.computeMorletCWT(tone(0.1)), hf = E.computeMorletCWT(tone(0.25));
    check(lf.lfPct > lf.hfPct && hf.hfPct > hf.lfPct, `band attribution: 0.1 Hz → LF (${lf.lfPct.toFixed(0)} %), 0.25 Hz → HF (${hf.hfPct.toFixed(0)} %)`);

    const lr = E.linearRegression([1, 2, 3], [2, 4, 6]);
    check(Math.abs(lr.slope - 2) < 1e-12 && Math.abs(lr.intercept) < 1e-12, 'linear regression on a line');
    check(E.linearRegression([5, 5], [1, 3]).slope === 0, 'linear regression with no x spread → slope 0, no division by zero');
    check(E.linearRegression([], []).intercept === 0, 'linear regression on nothing');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Display helpers');
{
    check(E.formatDuration(0) === '0s' && E.formatDuration(59) === '59s' && E.formatDuration(65) === '1m 5s' && E.formatDuration(3700) === '1h 1m', 'durations');
    for (const v of [NaN, undefined, null, Infinity, -5, 'abc'])
        check(!/NaN|Infinity|-/.test(E.formatDuration(v)), `formatDuration(${String(v)}) gives a valid duration (${E.formatDuration(v)})`);
    check(E.formatDuration(65.9) === '1m 5s', 'fractional seconds are not shown');
    const x = Array.from({ length: 50000 }, (_, i) => i), y = x.map(i => Math.sin(i / 100));
    y[12345] = 99; y[33333] = -99;
    const [dx, dy] = E.decimateXY(x, y, 2000);
    check(dx.length <= 2000 && dy.includes(99) && dy.includes(-99), 'decimation keeps peaks and troughs');
    check(dx.every((v, i) => !i || v > dx[i - 1]), 'decimated x stays increasing');
    const [sx] = E.decimateXY([1, 2, 3], [1, 2, 3], 2000);
    check(sx.length === 3, 'short series are not decimated');
    check(E.escapeHTML('<img src=x onerror="a">&\'') === '&lt;img src=x onerror=&quot;a&quot;&gt;&amp;&#39;' ||
          !/[<>"]/.test(E.escapeHTML('<img src=x onerror="a">')), 'HTML escaping of user text');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Settings');
{
    for (const junk of [null, undefined, 5, 'x', [], {}, { age: 'NaN', calibrationSecs: -5, autosaveSecs: 1e9, report: null, artifactRetro: 'x', visibleCharts: 7, appearance: null },
                        { report: { sections: null, scale: 'big' } }, { artifactMethod: 'evil', artifactRetro: { method: 'x', deltaMs: -1, percent: 1e6 } }]) {
        const e = throwsMsg(() => E.mergeSettings(junk));
        const m = e ? null : E.mergeSettings(junk);
        check(m && Number.isFinite(m.age) && m.age >= 10 && m.age <= 100 && m.calibrationSecs >= 1 && m.calibrationSecs <= 30 &&
              m.autosaveSecs >= 5 && m.autosaveSecs <= 120 && Number.isFinite(m.report.scale) &&
              ['delta', 'percent', 'median'].includes(m.artifactMethod) &&
              ['delta', 'percent', 'median', 'lipponen'].includes(m.artifactRetro.method) &&
              m.artifactRetro.deltaMs >= 50 && m.artifactRetro.percent <= 50,
              `corrupted settings ${JSON.stringify(junk)} fall back to valid values`);
    }
    E.__storage.set('theme', 'hacker');
    check(E.getThemeMode() === 'dark', 'an unknown stored theme falls back to dark');
    E.__storage.set('theme', 'light');
    check(E.getThemeMode() === 'light', 'a valid stored theme is used');
    E.__storage.delete('theme');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Storage blocked by the browser');
{
    const blocked = loadEngine();
    blocked.__eval(`Object.defineProperty(globalThis, 'localStorage', { get() { throw new Error('SecurityError: storage is blocked'); }, configurable: true });`);
    check(blocked.lsGet('x') === null, 'reading storage returns nothing instead of throwing');
    check(blocked.lsSet('x', '1') === false, 'writing storage reports failure instead of throwing');
    check(!throwsMsg(() => blocked.lsRemove('x')), 'removing from storage does not throw');
    check(blocked.getThemeMode() === 'dark', 'theme falls back to dark');
    check(!throwsMsg(() => blocked.setThemeMode('light')), 'changing the theme does not throw');
    check(blocked.citeHiddenAtStartup() === false, 'the citation message is still shown');
    check(!throwsMsg(() => blocked.setCiteHiddenAtStartup(true)), '"Don\'t show again" does not throw');
    check(!throwsMsg(() => blocked.loadSettings()) && blocked.__eval('appSettings.age') === blocked.__eval('DEFAULT_SETTINGS.age'), 'settings fall back to defaults');
}

// ═════════════════════════════════════════════════════════════════════════════
section('RR file import — formats');
{
    const one = E.parseRRFile('812\n845\n830\n');
    check(one.rr.join() === '812,845,830', 'one value per line (ms)');
    const sec = E.parseRRFile('0.812\n0.845\n0.830\n');
    check(sec.rr.every((v, i) => Math.abs(v - [812, 845, 830][i]) < 1e-9), 'one value per line in seconds → ms');
    const dc = E.parseRRFile('0,812\n0,845\n0,830\n');
    check(dc.rr.every((v, i) => Math.abs(v - [812, 845, 830][i]) < 1e-9), 'decimal commas');
    const bom = E.parseRRFile('﻿812\r\n845\r\n830');
    check(bom.rr.length === 3, 'byte-order mark and CRLF line ends');
    const cr = E.parseRRFile('812\r845\r830');
    check(cr.rr.length === 3, 'old Mac CR line ends');
    const csv = E.parseRRFile('time,RR (ms),HR\n0.8,812,74\n1.6,845,71\n2.4,830,72\n');
    check(csv.rr.join() === '812,845,830', 'CSV with an RR column next to time and HR columns');
    const tsvS = E.parseRRFile('Time\tRR (s)\n0.8\t0.812\n1.6\t0.845\n');
    check(tsvS.rr.every((v, i) => Math.abs(v - [812, 845][i]) < 1e-9), 'TSV with an RR column in seconds');
    const semi = E.parseRRFile('t;ibi\n1;0,812\n2;0,845\n3;0,830\n');
    check(semi.rr.length === 3 && Math.abs(semi.rr[0] - 812) < 1e-9, 'semicolon table with decimal commas');
    const sp = E.parseRRFile('1  812\n2  845\n3  830\n');
    check(sp.rr.join() === '812,845,830', 'space-separated columns (a 1, 2, 3 row counter is not taken for RR)');
    const idx = E.parseRRFile('n,value\n1,812\n2,845\n3,830\n4,820\n');
    check(idx.rr.join() === '812,845,830,820', 'short table with a row-number column picks the RR column');
    const cm = E.parseRRFile('# exported by X\n812\n# note\n845\n');
    check(cm.rr.join() === '812,845', 'comment lines are skipped');
    const junk = E.parseRRFile('812\nabc\n\n845\n-3\n0\nNaN\n830');
    check(junk.rr.join() === '812,845,830', 'non-numeric, negative and zero lines are dropped');
    check(throwsMsg(() => E.parseRRFile('a,b\nx,y\n')) !== null, 'a table without an RR-like column is reported');
    check(E.parseRRFile('').rr.length === 0, 'an empty file gives no values (reported later as too few)');
}

// ═════════════════════════════════════════════════════════════════════════════
section('RR file import — random input (fuzz)');
{
    const alphabet = '0123456789.,;\t \n\r-+eE#"abcRrIiBs()ms|﻿';
    let bad = null;
    for (let t = 0; t < 3000 && !bad; t++) {
        let s = ''; const L = Math.floor(rnd() * 400);
        for (let i = 0; i < L; i++) s += alphabet[Math.floor(rnd() * alphabet.length)];
        try {
            const o = E.parseRRFile(s, 'x.txt');
            if (!o.rr.every(v => Number.isFinite(v) && v > 0)) bad = 'non-positive or non-finite value from ' + JSON.stringify(s.slice(0, 60));
        } catch (e) {
            if (!/no column that looks like RR/.test(e.message)) bad = e.message + ' on ' + JSON.stringify(s.slice(0, 60));
        }
    }
    check(!bad, `3000 random texts: only positive finite values or a clear error${bad ? ' — ' + bad : ''}`);
}

// ═════════════════════════════════════════════════════════════════════════════
section('CardioTrace CSV round trip');
{
    const rr = synthRR(120).map(v => Math.round(v * 1000) / 1000), times = cumTimes(rr).map(v => Math.round(v * 1000) / 1000);
    const events = [
        { time: times[5], type: 'Stand', annotation: 'from "supine", fast', label: '' },
        { time: times[40], type: 'Note', annotation: 'left | right arm', label: '' },        // contains the CSV list separator
        { time: times[80], type: 'Exercise', annotation: 'line1\nline2', label: '' },
        { time: times[80] + 0.0001, type: 'Mark', annotation: '', label: '' }               // two events on one beat
    ];
    const session = { filename: 'round,trip "test"', startTime: Date.UTC(2026, 0, 2, 10, 0, 0), tags: ['rest', 'lab'],
                      rrIntervals: rr, timestamps: times, rawRRIntervals: rr, eventMarkers: events, calibrationSecs: 10,
                      device: { name: 'Polar H10 ABC', source: 'ecg' }, artifactFilter: { method: 'percent', percent: 20, correction: 'remove' } };
    const csv = E.storedSessionCSV(session);
    const back = E.parseRRFile(csv, 'x.csv');
    check(back.format.startsWith('CardioTrace CSV'), 'export is recognised as CardioTrace CSV');
    check(back.rr.length === rr.length && back.rr.every((v, i) => Math.abs(v - rr[i]) < 1e-6), 'RR values survive the round trip');
    check(back.times.every((v, i) => Math.abs(v - times[i]) < 1e-6), 'beat times survive the round trip');
    check(back.startTime === session.startTime, 'start time survives the round trip');
    check(back.tags.join() === 'rest,lab' && back.calibrationSecs === 10, 'tags and calibration survive');
    check(back.device && back.device.name === 'Polar H10 ABC' && back.device.source === 'ecg', 'device survives');
    check(back.events.length === 4, `all four events come back (${back.events.length})`);
    const note = back.events.find(e => e.type === 'Note');
    check(note && note.annotation === 'left | right arm', `an annotation containing " | " is kept whole (${note && note.annotation})`);
    check(back.events.find(e => e.type === 'Stand')?.annotation === 'from "supine", fast', 'quotes and commas in annotations survive');
    check(back.events.find(e => e.type === 'Exercise')?.annotation === 'line1\nline2', 'line breaks in annotations survive');
    // A stored session with fewer times than intervals still exports instead of throwing
    const e2 = throwsMsg(() => E.storedSessionCSV({ ...session, timestamps: times.slice(0, 10) }));
    check(!e2, 'export of an inconsistent stored session does not throw');
    // Imported sessions are built with consistent arrays
    const rec = E.buildImportedSession(back, { name: 'x.csv', lastModified: Date.now() });
    check(rec.rrIntervals.length === rec.timestamps.length && rec.rawRRIntervals.length === rec.rawTimestamps.length, 'imported session arrays are consistent');
    check(throwsMsg(() => E.buildImportedSession({ rr: [800, 810], times: null, events: [], tags: [] }, { name: 'x' }))?.message.includes('only 2'), 'too few values are reported');
    check(throwsMsg(() => E.buildImportedSession({ rr: Array(20).fill(5), times: null, events: [], tags: [] }, { name: 'x' }))?.message.includes('do not look like RR'), 'implausible values are reported');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Event placement in exports');
{
    const m = E.eventsByBeat([0, 1, 2, 3], [{ time: NaN }, null, { time: 1.4 }, { time: 1.6 }, { time: -10 }, { time: 99 }, undefined, { time: 'x' }]);
    const placed = [...m.values()].flat().length;
    check(placed === 4, `only events with a numeric time are placed (${placed})`);
    check(m.get(1)?.length === 1 && m.get(2)?.length === 1, 'events go to the nearest beat');
    check(m.get(0)?.length === 1 && m.get(3)?.length === 1, 'events before the first / after the last beat go to the ends');
    check(E.eventsByBeat([], [{ time: 1 }]).size === 0, 'no beats → no placements');
    check(E.csvField('a,b') === '"a,b"' && E.csvField('say "hi"') === '"say ""hi"""' && E.csvField(null) === '' && E.csvField('x\ny') === '"x\ny"', 'RFC 4180 quoting');
}

// ═════════════════════════════════════════════════════════════════════════════
section('Garmin FIT import');
{
    // Build a minimal FIT file: header, definition of HRV (global 78, field 0 = uint16[n]), one data record
    function fit(rrList, { truncateAt = null, bigEndian = false } = {}) {
        const body = [];
        const u16 = v => bigEndian ? [(v >> 8) & 255, v & 255] : [v & 255, (v >> 8) & 255];
        body.push(0x40, 0, bigEndian ? 1 : 0, ...u16(78), 1, 0, rrList.length * 2, 0x84);   // definition, local 0
        body.push(0x00, ...rrList.flatMap(u16));                                          // data, local 0
        const size = body.length;
        const hdr = [12, 0x10, 0, 0, size & 255, (size >> 8) & 255, 0, 0, 0x2E, 0x46, 0x49, 0x54];
        let bytes = [...hdr, ...body, 0, 0];
        if (truncateAt != null) bytes = bytes.slice(0, truncateAt);
        return new Uint8Array(bytes).buffer;
    }
    const ok = E.parseFitFile(fit([800, 810, 0xFFFF, 820]));
    check(ok.rr.join() === '800,810,820', 'HRV message read, 0xFFFF padding skipped');
    const be = E.parseFitFile(fit([800, 810], { bigEndian: true }));
    check(be.rr.join() === '800,810', 'big-endian definition');
    // Two records: a complete one, then a definition cut off by truncation → keep the first, flag it
    const first = new Uint8Array(fit([800, 810, 820]));
    const extra = [0x41, 0, 0, 78, 0, 5, 0, 2, 0x84];                                     // a definition with 5 fields, cut after 2
    const size = first.length - 14 + 3 + extra.length + 40;                                // declared size larger than the file
    const cut = new Uint8Array([...first.slice(0, 12), ...first.slice(12, first.length - 2), ...extra]);
    cut[4] = size & 255; cut[5] = (size >> 8) & 255;
    let res = null, err = null;
    try { res = E.parseFitFile(cut.buffer); } catch (e) { err = e; }
    check(!err, `a definition cut off by truncation does not throw a raw RangeError${err ? ' (' + err.message + ')' : ''}`);
    check(res && res.rr.join() === '800,810,820' && /TRUNCATED/.test(res.format), 'the data before the cut is kept and the file is marked truncated');
    let rangeErr = null;
    for (let t = 0; t < 3000 && !rangeErr; t++) {
        const L = 12 + Math.floor(rnd() * 200), b = new Uint8Array(L);
        for (let i = 0; i < L; i++) b[i] = Math.floor(rnd() * 256);
        b[0] = 12; b[8] = 0x2E; b[9] = 0x46; b[10] = 0x49; b[11] = 0x54;
        const sz = L - 12 + Math.floor(rnd() * 50); b[4] = sz & 255; b[5] = (sz >> 8) & 255; b[6] = 0; b[7] = 0;
        try { E.parseFitFile(b.buffer); } catch (e) { if (!e || typeof e.message !== 'string' || /bounds|offset/i.test(e.message) || e.name === 'RangeError') rangeErr = String(e && e.message); }
    }
    check(!rangeErr, `3000 random FIT-like files: only clear errors, never out-of-bounds reads${rangeErr ? ' — ' + rangeErr : ''}`);
    check(/not a FIT/.test(throwsMsg(() => E.parseFitFile(new Uint8Array(20).buffer))?.message || ''), 'non-FIT bytes are reported');
    check(E.isFitFile(new Uint8Array(4).buffer) === false, 'a 4-byte file is not a FIT file');
    check(/no beat-to-beat/.test(throwsMsg(() => E.parseFitFile(fit([0xFFFF, 0xFFFF])))?.message || ''), 'a FIT file without valid intervals is reported');
}

// ═════════════════════════════════════════════════════════════════════════════
console.log(`\n${passed}/${passed + failed} checks passed`);
process.exit(failed ? 1 : 0);
