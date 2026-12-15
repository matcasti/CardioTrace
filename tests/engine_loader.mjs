// Loads engine.js into a Node `vm` context with a permissive DOM stand-in, so its functions can be called directly.
// Shared by unit_tests.mjs and perf_tests.mjs.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

export const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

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

export function loadEngine() {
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

