#!/usr/bin/env node
// CardioTrace performance tests for the numerical code of engine.js (no browser, no install).
//
//   node tests/perf_tests.mjs            # exit code 0 = every budget met
//   node tests/perf_tests.mjs --report   # print the timings only, never fail
//
// Each workload is timed several times (median after a warm-up) and checked against a budget in milliseconds.
// Budgets are several times the time measured on a 2024 laptop, so they catch regressions (an accidental O(n²),
// recomputing a whole-session analysis on every beat) without failing on a slower machine. The scaling checks
// compare the time for 4n beats with the time for n beats, which does not depend on the machine at all.
import { loadEngine } from './engine_loader.mjs';

const REPORT_ONLY = process.argv.includes('--report');
const E = loadEngine();
const results = [];

let seed = 20261215;
const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
const synthRR = n => Array.from({ length: n }, (_, i) =>
    850 + 40 * Math.sin(2 * Math.PI * 0.1 * i * 0.85) + 25 * Math.sin(2 * Math.PI * 0.25 * i * 0.85) + (rnd() - 0.5) * 20);
const cumTimes = rr => { let t = 0; return rr.map(v => (t += v / 1000)); };
const withEctopics = rr => rr.map((v, i) => (i % 97 === 50 ? v * 0.6 : i % 97 === 51 ? v * 1.4 : v));

function timeIt(fn, { reps = 5, warm = 1 } = {}) {
    for (let i = 0; i < warm; i++) fn();
    const ts = [];
    for (let i = 0; i < reps; i++) { const t0 = performance.now(); fn(); ts.push(performance.now() - t0); }
    ts.sort((a, b) => a - b);
    return ts[ts.length >> 1];
}
function budget(name, ms, limit) {
    const ok = ms <= limit;
    results.push({ name, ms, limit, ok });
    console.log(`  ${ok || REPORT_ONLY ? 'PASS' : 'FAIL'} ${name}: ${ms.toFixed(2)} ms (budget ${limit} ms)`);
}
function scaling(name, fnOfN, n, maxRatio) {
    const t1 = timeIt(() => fnOfN(n), { reps: 5 }), t4 = timeIt(() => fnOfN(4 * n), { reps: 5 });
    const ratio = t4 / Math.max(t1, 0.05);
    const ok = ratio <= maxRatio;
    results.push({ name, ms: ratio, limit: maxRatio, ok });
    console.log(`  ${ok || REPORT_ONLY ? 'PASS' : 'FAIL'} ${name}: 4× data → ${ratio.toFixed(1)}× time (limit ${maxRatio}×; ${t1.toFixed(2)} → ${t4.toFixed(2)} ms)`);
}

// A 2-hour recording: ~8 500 beats
const RR2H = synthRR(8470), T2H = cumTimes(RR2H);
const RR2H_ECT = withEctopics(RR2H);

console.log('\nWhole-session analyses (2-hour recording, 8 470 beats)');
budget('Morlet wavelet spectrum (LF/HF)', timeIt(() => E.computeMorletCWT(RR2H)), 60);
budget('SRI of a stored session', timeIt(() => E.calculateSRI(RR2H, T2H)), 80);
budget('time-domain metrics', timeIt(() => E.computeSessionMetrics({ rrIntervals: RR2H, rawRRIntervals: RR2H })), 15);
budget('artifact filter, % rule (batch)', timeIt(() => E.cleanRRData(RR2H_ECT, T2H, { method: 'percent', percent: 20 })), 40);
budget('artifact filter, running median (batch)', timeIt(() => E.cleanRRData(RR2H_ECT, T2H, { method: 'median', level: 'medium' })), 60);
budget('envelope beat-time alignment', timeIt(() => E.refineBeatTimes(RR2H, T2H.map(t => t + 0.4))), 20);
budget('Lipponen & Tarvainen correction', timeIt(() => E.applyArtifactCorrection(RR2H_ECT, T2H, { method: 'lipponen', iterative: true }), { reps: 3 }), 500);

console.log('\nLive recording (what runs on every heart-rate notification, 2-hour session in memory)');
E.__eval(`rrIntervals = ${JSON.stringify(RR2H)}; timestamps = ${JSON.stringify(T2H)};`);
budget('1-minute window statistics', timeIt(() => E.recentWindowStats(T2H[T2H.length - 1]), { reps: 20 }), 2);
budget('RMSSD/SDNN ratio series', timeIt(() => E.computeVagalProxy(), { reps: 10 }), 5);
budget('Poincaré SD1/SD2', timeIt(() => E.computePoincareStats(RR2H), { reps: 10 }), 5);
// SRI on a new beat, after the spectrogram cached its wavelet result (the normal live path)
E.__eval('lastCWTResult = computeMorletCWT(rrIntervals);');
budget('SRI update on a new beat', timeIt(() => E.calculateSRI(), { reps: 20 }), 10);
{   // the Poincaré plot draws a display copy of the cloud (one SVG node per point): it must stay small and cheap
    const [px] = E.poincareDisplayPoints(RR2H);
    const ok = px.length <= E.__eval('POINCARE_MAX_POINTS') && px.length > 100;
    results.push({ name: 'Poincaré display points', ms: px.length, limit: 2000, ok });
    console.log(`  ${ok || REPORT_ONLY ? 'PASS' : 'FAIL'} Poincaré plot draws ${px.length} points for ${RR2H.length} beats (at most 2000)`);
    budget('Poincaré display copy', timeIt(() => E.poincareDisplayPoints(RR2H), { reps: 10 }), 30);
}

console.log('\nFiles');
const BIG = Array.from(synthRR(300000), v => v.toFixed(1)).join('\n');
budget('parse a 300 000-line RR file', timeIt(() => E.parseRRFile(BIG, 'big.txt'), { reps: 3 }), 1200);
const csvSession = { rrIntervals: RR2H, timestamps: T2H, eventMarkers: [{ time: 60, type: 'Start' }], filename: 'x', startTime: Date.now() };
budget('CSV export of a 2-hour session', timeIt(() => E.rrCsvBody(RR2H, T2H, csvSession.eventMarkers)), 40);

console.log('\nScaling (independent of the machine: linear code takes ~4× for 4× data)');
const pool = synthRR(40000), poolT = cumTimes(pool);
scaling('time-domain metrics', n => E.computeSessionMetrics({ rrIntervals: pool.slice(0, n) }), 10000, 8);
scaling('artifact filter (running median)', n => E.cleanRRData(pool.slice(0, n), poolT.slice(0, n), { method: 'median', level: 'medium' }), 10000, 8);
scaling('envelope beat-time alignment', n => E.refineBeatTimes(pool.slice(0, n), poolT.slice(0, n).map(t => t + 0.4)), 10000, 8);

const failed = results.filter(r => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} performance checks passed`);
process.exit(failed.length && !REPORT_ONLY ? 1 : 0);
