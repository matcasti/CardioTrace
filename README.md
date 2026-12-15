# ❤️ CardioTrace

> **Real-time Heart Rate Variability Analysis for Polar H10**
> Runs entirely in the browser — no server, no install, no dependencies to manage.

---

## How to cite

If you use CardioTrace in a publication, please cite:

> Castillo-Aguilar, M.; Mabe-Castro, D.; Viscor, G.; Núñez-Espinosa, C. CardioTrace: An Open-Source Browser-Based Platform for Real-Time RR Interval Acquisition and Event Annotation in Public Health and Environmental Heart Rate Variability Research. *Technologies* **2026**, *14*, 864. https://doi.org/10.3390/technologies14120864

The published article (PDF) is in [`manuscript/`](manuscript/README.md), with the version of the code it describes.

```bibtex
@article{CastilloAguilar2026CardioTrace,
  author  = {Castillo-Aguilar, Mat{\'i}as and Mabe-Castro, Diego and Viscor, Gin{\'e}s and N{\'u}{\~n}ez-Espinosa, Cristian},
  title   = {{CardioTrace}: An Open-Source Browser-Based Platform for Real-Time {RR} Interval Acquisition and Event Annotation in Public Health and Environmental Heart Rate Variability Research},
  journal = {Technologies},
  year    = {2026},
  volume  = {14},
  number  = {12},
  pages   = {864},
  doi     = {10.3390/technologies14120864}
}
```

The app shows the same reference in a message at start-up (with *Copy citation* and *Copy BibTeX* buttons and a *Don't show this at start-up* box) and at any time from the ❝ button in the header.

---

## Table of Contents

1. [Overview](#overview)
2. [Feature Summary](#feature-summary)
3. [Architecture](#architecture)
4. [File Structure](#file-structure)
5. [Setup & Requirements](#setup--requirements)
6. [Bluetooth Device Support](#bluetooth-device-support)
7. [User Interface Guide](#user-interface-guide)
   - [Controls Panel](#controls-panel)
   - [Stats Grid](#stats-grid)
   - [Stress Recovery Index (SRI)](#stress-recovery-index-sri)
   - [Charts](#charts)
   - [History Panel](#history-panel)
   - [Settings](#settings)
8. [Signal Pipeline](#signal-pipeline)
   - [Calibration & Artifact Rejection](#calibration--artifact-rejection)
   - [RR Interval Storage (Raw vs. Clean)](#rr-interval-storage-raw-vs-clean)
9. [HRV Metrics Reference](#hrv-metrics-reference)
   - [Time Domain](#time-domain)
   - [Frequency Domain — Lomb-Scargle PSD](#frequency-domain--lomb-scargle-psd)
   - [Frequency Domain — Morlet CWT Spectrogram](#frequency-domain--morlet-cwt-spectrogram)
   - [Geometric — Poincaré Plot](#geometric--poincaré-plot)
10. [Stress Recovery Index (SRI) Deep-Dive](#stress-recovery-index-sri-deep-dive)
11. [Settings Reference](#settings-reference)
12. [Data Export](#data-export)
    - [CSV Format](#csv-format)
    - [TXT Format](#txt-format)
    - [HTML Report](#html-report)
    - [Bulk ZIP Download](#bulk-zip-download)
13. [Session History & IndexedDB](#session-history--indexeddb)
14. [Chart Layout (GridStack)](#chart-layout-gridstack)
15. [Theming](#theming)
16. [Key Constants & Configuration](#key-constants--configuration)
17. [Performance](#performance)
18. [Known Bugs & Audit Notes](#known-bugs--audit-notes)
19. [iOS / Mobile Notes](#ios--mobile-notes)
20. [Contributing](#contributing)
21. [License](#license)

---

## Overview

CardioTrace connects to a **Polar H10** chest-strap heart-rate monitor via the [Web Bluetooth API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Bluetooth_API) and streams raw RR intervals (beat-to-beat timings) in real time. It computes a comprehensive set of HRV metrics, visualises them across seven interactive charts, and calculates a composite **Stress Recovery Index (SRI)** score. All session data is persisted locally in **IndexedDB** and can be exported as CSV, plain-text RR lists, or a print-ready HTML report.

The entire application is three static files — `index.html`, `style.css`, and `engine.js` — with no build step and no backend. It can be served from any static host or opened directly from the filesystem (with a browser that supports Web Bluetooth over a `file://` origin, which Chrome currently allows on some platforms).

---

## Feature Summary

| Category | Feature |
|---|---|
| **Connection** | Web Bluetooth (HR + PMD + Battery services) |
| **ECG** | Live ECG waveform at 130 Hz (Polar PMD protocol) |
| **HRV — Time domain** | RMSSD, SDNN, pNN50, mean RR, avg HR |
| **HRV — Frequency domain** | Lomb-Scargle PSD; VLF / LF / HF band powers |
| **HRV — Spectrogram** | Morlet CWT (ω₀ = 6, 4 Hz interpolation), rendered as heatmap |
| **HRV — Geometric** | Poincaré plot with SD1 / SD2 ellipse overlay |
| **Composite score** | Stress Recovery Index (SRI), 0–100 |
| **HR zones** | 5 training zones derived from age-based max HR |
| **RMSSD/SDNN ratio** | Rolling short-term / overall variability ratio (descriptive; ≈ monotonic function of SD1/SD2) |
| **Calibration** | Configurable warm-up period (default 8 s) automatically discarded |
| **Artifact rejection** | Real-time per-beat validation + configurable max Δ threshold |
| **Data quality** | Live percentage of accepted vs. raw intervals |
| **Event markers** | Timestamped event types with free-text annotations |
| **Session tags** | Free-form tag chips per session |
| **Auto-save** | Periodic IndexedDB writes (configurable interval) |
| **History** | Card view + sortable/filterable table view |
| **Export** | CSV with metadata header, plain-text RR, HTML report, bulk ZIP |
| **Layout** | Draggable and resizable charts via GridStack; layout saved to localStorage |
| **Theme** | Dark (default) / Light toggle, persisted to localStorage |
| **Cinema mode** | Hides controls panel to maximise chart area |
| **Settings** | Age, calibration period, autosave interval, rolling window, artifact threshold, chart visibility |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser tab (single-origin, no server)                         │
│                                                                 │
│  index.html ─── DOM structure, modal panels, chart containers   │
│  style.css  ─── CSS custom properties, all component styles     │
│  engine.js  ─── All application logic (BLE, math, charts, DB)   │
│                                                                 │
│  External CDN scripts (loaded at runtime):                      │
│    • Plotly.js 2.27  – chart rendering (cartesian bundle)       │
│    • GridStack 8.4   – drag/resize layout engine                │
│    • JSZip 3.10      – ZIP export (fetched when the page is     │
│                        idle, or on the first ZIP export)        │
│                                                                 │
│  Browser APIs:                                                  │
│    • Web Bluetooth API  – device communication                  │
│    • IndexedDB          – session storage                       │
│    • Canvas 2D          – SRI gauge rendering                   │
│    • Web Share API      – iOS export fallback                   │
└─────────────────────────────────────────────────────────────────┘
```

### Data flow (live session)

```
Polar H10 (BLE)
    │
    ├─ HR Measurement characteristic (0x2A37)
    │       └─ handleHRData()
    │               ├─ Raw RR → rawRRIntervals[] / rawTimestamps[]
    │               ├─ isValidRRInterval() → rrIntervals[] / timestamps[]
    │               └─ Triggers: updateStats(), chart updates (throttled)
    │
    └─ PMD Data characteristic (fb005c82-...)
            └─ handleECGData()
                    └─ ecgData[] / ecgTimestamps[]  →  updateECGChart()

State arrays (in-memory, also written to IndexedDB every N seconds):
    rrIntervals[]        – clean, artifact-rejected RR intervals (ms)
    timestamps[]         – corresponding session-relative timestamps (s)
    rawRRIntervals[]     – all post-calibration intervals before rejection
    rawTimestamps[]      – corresponding raw timestamps
    rollingRMSSD[]       – precomputed rolling RMSSD values
    ecgData[]            – ECG amplitude samples (µV)
    eventMarkers[]       – timestamped user-placed markers
    sessionTags[]        – string tags for the current session
```

---

## File Structure

```
cardiotrace/
├── index.html      Layout, modals, chart containers, inline SVG for SRI info button
├── style.css       All styles; CSS custom properties drive theming
└── engine.js       Entire application logic:
                      ├─ BLE constants & device management
                      ├─ State variables
                      ├─ Settings (load / save / apply)
                      ├─ GridStack initialisation
                      ├─ PSD: Lomb-Scargle periodogram
                      ├─ CWT: Morlet spectrogram (FFT-based)
                      ├─ Poincaré SD1/SD2
                      ├─ Rolling RMSSD (O(n) sliding window)
                      ├─ Vagal proxy
                      ├─ HR zones
                      ├─ SRI calculation & gauge (Canvas)
                      ├─ IndexedDB CRUD
                      ├─ Session auto-save
                      ├─ History render (cards + table)
                      ├─ Export (CSV / TXT / HTML report / ZIP)
                      ├─ Event markers & annotations
                      ├─ Tag management
                      ├─ Plotly chart init & update functions
                      └─ UI event listeners & initialisation IIFE
```

---

## Setup & Requirements

### Browser
- **Chrome 56+** or **Edge 79+** on desktop (Windows / macOS / Linux / Android)
- Web Bluetooth is **not supported** in Firefox or Safari
- The page must be served over **HTTPS** or `localhost`; `file://` works on some Chromium builds but is not guaranteed

### Serving locally

```bash
# Python 3
python -m http.server 8080

# Node (npx)
npx serve .

# Then open: http://localhost:8080
```

No npm install, no build step.

---

## Bluetooth Device Support

CardioTrace communicates using three standard BLE services:

| Service | UUID | Purpose |
|---|---|---|
| Heart Rate | `0000180d-0000-1000-8000-00805f9b34fb` | RR intervals + HR value |
| Polar Measurement Data (PMD) | `fb005c80-02e7-f387-1cad-8acd2d8df0c8` | Raw ECG streaming |
| Battery | `0000180f-0000-1000-8000-00805f9b34fb` | Battery percentage |

**Characteristics used:**

| Characteristic | UUID | Direction |
|---|---|---|
| HR Measurement | `00002a37-...` | Notify |
| Battery Level | `00002a19-...` | Notify + Read |
| PMD Control | `fb005c81-...` | Write + Notify |
| PMD Data | `fb005c82-...` | Notify |

The app requests ECG streaming with the byte sequence `[0x02, 0x00, 0x00, 0x01, 0x82, 0x00, 0x01, 0x01, 0x0E, 0x00]` (130 Hz, 14-bit resolution). ECG streaming gracefully degrades — if the device doesn't support it, HR-only mode continues normally.

> **Tested device:** Polar H10. Other BLE heart-rate monitors that implement the standard HR Measurement characteristic will supply RR intervals; ECG will be unavailable on non-Polar hardware.

### Other RR sources

**Any sensor exposing the standard Heart Rate service and putting RR intervals in its packets works** (e.g. Garmin HRM-Dual / HRM-Pro / HRM 200, Wahoo TICKR, Coospo / Magene straps, optical armbands with an HRV mode). Only the Polar H10 has been validated. What the app does with them:

| Situation | Behaviour |
|---|---|
| Device sends HR but no RR intervals (e.g. most watches in *broadcast HR* mode) | After 10 such packets a notice under *Connection* says so; it disappears as soon as RR intervals arrive |
| No ECG stream (any non-Polar sensor) | After 6 s the ECG plot shows *ECG not available for this device* instead of staying empty |
| Optical / pulse sensor (PPG) recognised by name (Verity Sense, OH1, Scosche Rhythm, Whoop, Garmin / Coros / Amazfit watches…) | Caution notice: pulse-derived intervals are less precise and motion-sensitive |
| Every recording | `device: { name, source }` stored with the session (`source`: `ecg` — confirmed by an ECG stream or a chest-strap name —, `ppg`, `unknown`); written to the CSV header (`# Device:`), the report and the History card |

The sensor type cannot be read from the standard profile, so `ppg` / `ecg` from a name is an inference; `unknown` is used otherwise. ANT+ and vendor clouds (Garmin Connect…) are not reachable from a browser: for a Garmin watch, import the activity's .FIT file (see *Import*).

### Import

*History → 📥 Import* (several files at once) turns RR files into ordinary stored sessions — searchable, restorable, analysable and exportable like recordings:

| Format | Detection |
|---|---|
| CardioTrace CSV (clean or raw) | `Timestamp (s),RR Interval (ms),…` header: time stamps, events (with annotations), name, date, tags, device and calibration are restored — export → import is lossless |
| One value per line (Elite HRV, Kubios, HRV Logger…) | ms, or seconds when the median is < 10; decimal commas accepted |
| Garmin / ANT **.FIT** | beat-to-beat intervals of the HRV messages (written when HRV / beat-to-beat logging is on, usually with a chest strap) and the session start time; a dependency-free reader handles both byte orders, developer fields and compressed timestamps; truncated files import their data and are flagged |
| CSV / TSV / semicolon / space-separated tables (e.g. Kubios text export) | the column named RR / RRI / IBI / NN / PPI / interval, otherwise the first column whose median is a plausible RR and that is not a monotonic time axis; units from the header (`ms`, `s`) or the median |

The file values are stored as the raw stream and cleaned with the same artifact filter as live data; beat times are the cumulative RR sum when the file has none. The start time comes from the file (CardioTrace CSV) or is estimated from the file's modification date (flagged in `importedFrom.startEstimated`). Imports are assigned to the active subject. Files with fewer than 10 values, or whose values are mostly outside 250–2000 ms, are rejected and listed in the summary.

---

## User Interface Guide

### Interface (2026-12 refresh)

- **Top bar** (stays on screen while scrolling): logo, the five tabs, and on the right *How to cite*, *Settings*, *Theme* and *Cinema*. The tabs are a keyboard tab list: Tab reaches the active tab, ← / → move between tabs, Home / End jump to the first / last. On phones the tabs move to a second row.
- **Look:** calm slate surfaces in the dark theme (light theme equally styled), one accent colour (Settings → Appearance), sentence-case labels, tabular figures for every live number, the system font (no web fonts are downloaded). Text meets WCAG AA contrast in both themes, every control shows a focus ring, and *Animations* off or the system's *reduce motion* stops all motion.
- **Context banner** at the top of *Record*: with no data it shows the four steps (subject & protocol → connect → mark events → disconnect) plus *Open a saved session* / *Import RR files*; while a saved session is shown it names it (subject, date, duration, sensor, artifact filter) with *Artifacts*, *Report* and *Close*. Live recordings hide it.
- **Saved vs. live:** with a saved session open, *Reset session* becomes *Close session* (no confirmation — the session stays in History), *Mark event* becomes *Events* (the session's event list, where events can be deleted; no new events without a live clock), the heart-rate card shows the session mean, and the ECG plot says whether ECG was stored.
- **Empty lists say why and offer the next step:** *No sessions yet* (Go to Record / Import RR files), *No sessions match these filters* (Clear filters), *No subjects yet* (Add subject).
- **Notifications** are non-blocking toasts; while a drawer or dialog is open they stay underneath it, so they never cover its buttons. Only destructive actions ask for confirmation.
- **Analyze / History / Export** show SRI and LF/HF for every session (computed from the clean series when a session never stored them).

### Controls Panel

Two cards across the top of *Record* (hidden in Cinema mode):

**Session strip** (the recorder's front panel)
- Status light and text (Not Connected / Calibrating / Connected) and the session clock (counts up from the end of calibration)
- `Connect device` — the browser's Bluetooth device picker; `Disconnect` — saves the session to History, then disconnects
- `Mark event` (live) / `Events` (saved session) — opens the event drawer; markers appear on the RR and rolling RMSSD plots
- `Reset session` (prompts) / `Close session` (saved session)
- Signal quality, battery, heart-rate zone and data quality (share of intervals that passed the artifact filter)
- Subject and protocol (with *Change* / *Start*), and session tags

**Export this session**
- Session name
- `Download` (CSV or TXT) · `Copy` (clipboard)
- `Report` (printable HTML report; ⚙ chooses its contents) · `Artifacts`
- `RR only` (plain-text RR list), `Include raw data` (unfiltered intervals), `ECG file` (stored ECG as a separate CSV)

### Stats Grid

Four always-visible cards showing 1-minute rolling values:

| Card | Metric | Notes |
|---|---|---|
| Heart Rate | BPM from HR characteristic | Updates on every packet |
| RMSSD (1 min) | Root mean square of successive differences | Filtered to last 60 s of timestamps |
| RR Intervals | Total clean sample count | Running total |
| Avg RR (1 min) | Mean RR over last 60 s | Converted to ms |

Cards pulse with a glow animation on new data receipt (`is-live` class + `value-flash` transition).

### Stress Recovery Index (SRI)

A prominent section between the stats grid and charts. Contains:
- **Gauge** — Canvas-drawn arc dial (0–100), responsive to container width, redrawn on ResizeObserver
- **Score overlay** — Animated counter with easing
- **Component readouts** — RMSSD, LF/HF, HR Recovery
- **Status banner** — Colour-coded interpretation (Excellent / Good / Fair / Poor)
- **ⓘ Info button** — Opens a slide-in panel with full methodology, component weights, scale guide, and scientific references

### Charts

Seven Plotly charts arranged in a GridStack drag-and-resize layout:

| Chart ID | Description | Minimum data |
|---|---|---|
| `ecgChart` | Raw ECG waveform at 130 Hz | Any ECG samples |
| `rrChart` | RR intervals over session time; event markers as vertical dashed lines | 1 interval |
| `rollingRMSSDChart` | Rolling RMSSD sliding window; event markers | 30 s of data |
| `poincareChart` | Scatter plot RR(n) vs RR(n+1) with SD1/SD2 ellipse and identity line | 2 intervals |
| `psdChart` | Morlet CWT spectrogram (heatmap); VLF/LF/HF band percentage annotations | 50 intervals |
| `hrChart` | HR (bpm) over time with coloured training zone bands | 1 interval |
| `vagalProxyChart` | Rolling RMSSD/SDNN ratio (descriptive); 0.5 reference line | 30 s of data |

Charts with insufficient data show a short message over a blurred background (`chart-blurred` class).

### History Panel

Slide-in panel from the right, triggered by the floating `📚` button.

**Card view** — One card per session, showing:
- Date/time, duration, filename, tags
- Stats: samples, avg RR, RMSSD, SRI (colour-coded), events
- Actions: Download (💾), Delete (🗑️)
- Click anywhere on the card (outside action buttons) to **restore** the session

**Table view** — Wide modal with a full sortable table:
- Columns: Date, Name, Duration, Samples, Avg RR, RMSSD, SRI, Events, Tags, Actions
- Per-row actions: Restore (↩️), Download (💾), Rename (✏️), Delete (🗑️)
- Checkbox column for multi-select bulk operations
- Separate search/tag/sort filters synced from the sidebar

**Search & Filters** (both views):
- Free-text search across filename and date string
- Tag dropdown (populated from all tags across saved sessions)
- Sort: Newest / Oldest / Longest / Shortest

### Settings

Slide-in panel from the right, triggered by the `⚙️` button:

- **Profile** — Age slider (used for max HR and zone calculations)
- **Recording** — Calibration period, autosave interval
- **HRV Analysis** — Rolling window duration, artifact rejection threshold (chip selector)
- **Visible Charts** — Toggle each of the 7 charts on/off
- **Chart Layout** — Reset to default GridStack layout

---

## Signal Pipeline

### Calibration & Artifact Rejection

When the device connects, a **calibration period** begins immediately (default 8 seconds, configurable 5–30 s). During this period:
- The status indicator shows "Calibrating..." with an amber pulse
- HR values still update in the stats display
- **No RR intervals are stored** in either `rrIntervals` or `rawRRIntervals`
- `calibrationStartTime` remains `null`

After the calibration period, `calibrationStartTime` is set to `Date.now()`. All subsequent timestamps are calculated as `(Date.now() - calibrationStartTime) / 1000` seconds. This baseline is used consistently across all stats calculations, chart time axes, event markers, exports, and auto-saves.

**Per-beat validation** (`rrFilterStep()`, shared by the live stream and by `cleanRRData()`):

```
1. Physiological bounds:  250 ms ≤ RR ≤ 2000 ms  (i.e., 30–240 BPM)
2. Successive difference:  |RR[i] − last accepted RR| ≤ artifactThreshold
   Threshold options: 150 ms (Strict) | 300 ms (Moderate, default) | 500 ms (Loose)
3. Re-anchoring:  REANCHOR_BEATS (= 3) consecutive in-range intervals that fail rule 2 but agree
   with each other within the threshold are all accepted and become the new reference
```

Rule 3 prevents a lock-out: with rules 1–2 alone, a single plausible-but-wrong accepted interval (e.g. 1500 ms
right after calibration) made every following normal beat fail rule 2 for the rest of the session. Isolated
ectopic beats (short–long pairs) never form a consistent run and are still rejected. On the two-strap
recording in `manuscript/raw_data/` (1002 intervals) rules 1–3 give exactly the same clean series as rules 1–2
at all three thresholds.

Intervals that pass validation go into `rrIntervals[]` / `timestamps[]`.

#### Detection methods (live and retrospective)

| Method | Rule | Live | Retrospective |
|---|---|---|---|
| **Δ previous** | 250–2000 ms and \|RR − previous accepted\| ≤ 150 / 300 / 500 ms, re-anchoring | ✓ | ✓ |
| **% previous** (default, 20 %) | \|RR − previous accepted\| ≤ 10 / 20 / 30 % of it, re-anchoring | ✓ | ✓ |
| **Local median** (Kubios threshold levels) | \|RR − median of 11 beats\| ≤ 45 / 35 / 25 / 15 / 5 % of the median (very low … very strong); running median live, centred median retrospectively | ✓ | ✓ |
| **Automatic — Lipponen & Tarvainen (2019)** | classifies ectopic, missed, extra and long/short beats from the dRR and mRR series with adaptive (quartile-based) thresholds; optionally iterative | — | ✓ |

**Correction** (retrospective): *Removed* drops the flagged intervals (both intervals of an ectopic or extra beat); *Corrected* replaces them by linear interpolation in time (per-beat methods) or, for the automatic method, merges extra beats, splits missed beats and moves ectopic / long-short beats to the midpoint of their neighbours (NeuroKit2's Kubios correction), which preserves the total duration. Live recordings always remove (a beat cannot wait for its successor).

**Where:** *Settings → Artifact Rejection* (Δ chips, or *More methods…*) chooses the live method; it is **fixed when a recording starts** and stored with the session (`artifactFilter`), so one session never mixes two criteria. The 🧹 button in *Record → Export Data* opens the panel for the session shown (preview of raw vs. clean with flagged beats; *Apply* re-cleans the stored session), and *Export → 🧹 Artifacts…* re-cleans all selected sessions. The raw stream is never modified, so a session can be re-cleaned any number of times. The filter is written to the CSV header (`# Artifact Filter:`), the report and the History card.

**Robustness:** non-finite or non-positive intervals are flagged and excluded before the automatic method runs; raw time stamps that are missing, non-finite or decreasing are rebuilt from the cumulative RR sum; rolling quantiles use a sorted sliding window (60 000 beats ≈ 0.1 s). Retrospective settings read from storage or an imported settings file are validated.

The automatic method is a line-by-line port of NeuroKit2 0.2.13 (`signal_fixpeaks(method="kubios")`); `verification/compare_artifacts.py` checks that the detections are identical and the corrected peaks agree within one sample.
All post-calibration intervals (pass or fail) go into `rawRRIntervals[]` / `rawTimestamps[]`.

**Data Quality** is displayed as `(rrIntervals.length / rawRRIntervals.length) × 100 %`.

### RR Interval Storage (Raw vs. Clean)

The dual-array scheme enables:
- Accurate data quality reporting at all times
- Export of either cleaned or raw data (toggle in the Export section)
- Transparent session restore — old sessions stored before v2 of the format are re-cleaned on restore using the current artifact threshold

---

## HRV Metrics Reference

### Time Domain

| Metric | Computation | Typical reference (5-min resting) |
|---|---|---|
| Mean RR | Arithmetic mean of `rrIntervals` | 600–1000 ms |
| RMSSD | √(Σ(RR[i]−RR[i−1])² / (N−1)) | 20–50 ms |
| SDNN | √(Σ(RR[i]−mean)² / (N−1)) — sample SD, as in Kubios HRV and NeuroKit2 | 50–100 ms |
| pNN50 | successive differences > 50 ms ÷ number of NN intervals × 100 (Task Force 1996; NeuroKit2, Kubios) | — |

The **1-minute rolling** RMSSD shown in the stat card and exported header uses only the RR intervals whose timestamps fall within the last 60 s of session time.

### Frequency Domain — Lomb-Scargle PSD

`calculatePSD()` uses a **Lomb-Scargle periodogram** on the non-uniformly sampled RR series (no interpolation required). The spectrum is computed at 0.5 mHz resolution from 0.003 Hz to 0.4 Hz, then normalised so that the integral equals the signal variance (ms²), giving units of **ms²/Hz**.

Frequency bands:

| Band | Range | Interpretation |
|---|---|---|
| VLF | 0.003–0.04 Hz | Very low frequency; thermoregulation, RAAS |
| LF | 0.04–0.15 Hz | Mixed sympathetic + parasympathetic; baroreflex |
| HF | 0.15–0.40 Hz | High frequency; respiratory sinus arrhythmia (vagal) |

Band powers are integrated with the trapezoidal rule (`integrateBandPower()`). This function is used only in the standalone PSD path; the spectrogram uses its own CWT-based integration.

> **Note:** The Lomb-Scargle PSD functions are currently **not called** by the UI (they are kept as utilities). The spectrogram chart, the LF/HF value and the SRI use the Morlet CWT pipeline exclusively.

### Frequency Domain — Morlet CWT Spectrogram

`computeMorletCWT()` implements the **Morlet continuous wavelet transform** following Torrence & Compo (1998):

1. **Interpolation** — `interpolateRRUniform()` resamples the non-uniform RR series to a uniform grid at `CWT_FS = 4 Hz` with **monotone cubic (PCHIP) interpolation**, using cumulative beat times as the time axis. (Linear interpolation low-pass-filters the series and inflated LF/HF by ≈25 % on synthetic signals; see `verification/`.)
2. **Windowing** — At most the last 1200 samples (~5 min) are used to bound computation.
3. **Demean** — DC offset is removed before transform.
4. **Zero-padding** — To the next power-of-2 × 2 to reduce circular wrap-around artifacts.
5. **FFT** — In-place Cooley-Tukey radix-2 FFT (`fftInPlace()`).
6. **Wavelet filter** — For each of `CWT_VOICES = 32` log-spaced frequencies (0.005–0.40 Hz), a Morlet wavelet spectrum is computed in the frequency domain. The normalisation factor `√(2π·s/dt) · π^(-1/4)` preserves energy across scales.
7. **IFFT** — Per-voice complex time series retrieved via IFFT.
8. **Scalogram** — Scale-rectified power `|W(s,t)|² / s` (Liu et al., 2007) stored per voice per time point.
9. **Band powers** — Band variance in ms² from Torrence & Compo Eq. 24, time-averaged: `var_band = (δj·δt / C_δ) · Σ_j mean_t(|W_j|²/s_j)` with `C_δ = 0.776` (Morlet, ω₀ = 6) and `δj` the scale spacing in octaves. VLF / LF / HF are 0.003–0.04 / 0.04–0.15 / 0.15–0.40 Hz (the lowest analysed frequency is 0.005 Hz).
10. **LF/HF ratio** — `lfPow / hfPow`.

Accuracy is documented in `verification/` (exact signals: band variances within 1–3 % of the true value; full pipeline on synthetic RR series: LF/HF within +1 to +8 %).

The result is cached in `lastCWTResult` and reused by the SRI calculation within the same heartbeat cycle to avoid redundant computation.

**Display decimation** — The scalogram is decimated to ~1 Hz before passing to Plotly to keep rendering responsive. Colours represent `log₁₀(power)`.

### Geometric — Poincaré Plot

`computePoincareStats()` derives SD1 and SD2 from the full RR series:

```
SD1 = SDSD / √2                (short-term, parasympathetic)
SD2 = √(2·SDNN² − ½·SDSD²)     (long-term, sympathetic + parasympathetic)
```
with `SDSD` the sample standard deviation of successive differences and `SDNN` the sample standard deviation of the series (Brennan et al., 2001).

`generateEllipseTrace()` draws the 1-SD ellipse in the rotated (45°) coordinate system. The identity line `RR(n) = RR(n+1)` is overlaid as a dashed reference.

---

## Stress Recovery Index (SRI) Deep-Dive

`calculateSRI()` computes a composite score on a 0–100 scale from three components:

### Component 1 — RMSSD (35% weight)

```
rmssdNormalized = min(100, (RMSSD / 100) × 100)
```

Higher RMSSD → higher score. The 100 ms anchor point maps to a normalised score of 100 (clamped).

### Component 2 — LF/HF Ratio (35% weight)

Inverse relationship — lower ratio indicates better parasympathetic recovery:

| LF/HF range | Normalised score |
|---|---|
| ≤ 0.5 | 100 |
| 0.5 – 2.0 | Linear 100 → 70 |
| 2.0 – 3.0 | Linear 70 → 40 |
| > 3.0 | Linear 40 → 0 (floor 0) |

The LF/HF ratio is sourced from `lastCWTResult` when the cached result matches the current data length (avoiding a redundant full CWT pass), otherwise a fresh CWT is computed.

### Component 3 — HR Recovery Rate (30% weight)

```
recoveryRate = max(
    (peakHR − avgHR) / peakHR × 100,
    (peakHR − minHR) / peakHR × 100
)
hrRecoveryNormalized = min(100, max(0, recoveryRate))
```

### Composite

```
SRI = rmssdNormalized × 0.35 + lfhfNormalized × 0.35 + hrRecoveryNormalized × 0.30
```

Rounded to the nearest integer.

### Score interpretation

| Range | Category | Status class |
|---|---|---|
| 75–100 | Excellent Recovery | `excellent` |
| 55–74 | Good Recovery | `good` |
| 35–54 | Fair Recovery | `fair` |
| 0–34 | Poor Recovery | `poor` |

### SRI Gauge

`drawSRIGauge(score)` uses the Canvas 2D API to render a multi-layer arc gauge:
- Background arc with 4 colour-banded segments
- Score arc with gradient + glow
- Tick marks (adaptive density; labels at 0, 25, 50, 75, 100 for sizes ≥ 250 px)
- Score indicator dot at the arc tip
- Centre decorative ring

The gauge is redrawn via a `ResizeObserver` on the wrapper element for responsive sizing. Device pixel ratio scaling (`window.devicePixelRatio`) keeps it sharp on HiDPI displays.

---

## Settings Reference

All settings are serialised to `localStorage` under the key `cardioTraceSettings`.

| Setting | Key | Default | Range / Options |
|---|---|---|---|
| Age | `age` | 30 | 10–100 years |
| Calibration period | `calibrationSecs` | 8 | 5–30 s |
| Auto-save interval | `autosaveSecs` | 10 | 10–120 s |
| Rolling window | `rmssdWindow` | 60 | 30–300 s |
| Artifact threshold | `artifactThreshold` | 300 | 150 (Strict) / 300 (Moderate) / 500 (Loose) ms |
| Visible charts | `visibleCharts.*` | all `true` | Per-chart boolean |

---

## Data Export

### CSV Format

The CSV file consists of a **metadata header block** (lines starting with `#`) followed by columnar data.

**Header fields:**

```
# CardioTrace HRV Data Export     ← "# Polar H10 HRV Data Export" before 2026-11
# Generated: <ISO timestamp>
# Date: <session start>
# Duration: <formatted duration>
# Filename: <session name>
# Device: <name> — <ECG chest strap | optical pulse sensor (PPG) | unknown sensor …>   (imports: # Source: imported file <name> (<format>))
# Tags: <comma-separated>
# Data Type: Clean (artifacts removed) | Raw (uncleaned)
# Total RR Intervals: <N>
# Valid Intervals: <N> (<quality %>)
# Removed Artifacts: <N>
# Artifact Filter: <method, threshold, correction>   ("not recorded" for sessions saved before 2026-11)
# Calibration Period: <N> seconds (excluded from data)   ← value used for that recording; "not recorded" for sessions saved before 2026-11
# Total Events: <N>
# Event Types: <comma-separated list>
```

**Data columns:**

```
Timestamp (s), RR Interval (ms), Event Type, Annotation
```

- `Timestamp` — seconds since `calibrationStartTime` (i.e., session-relative, not wall clock). The last interval of each Bluetooth notification is dated at its arrival and earlier intervals of the same notification by subtracting the intervals that follow them (`packetBeatTimes()`); times never decrease
- `Event Type` / `Annotation` — each event is written once, on the beat nearest to its time; several events on the same beat are joined with ` | `
- Fields containing commas, quotes or line breaks are quoted as in RFC 4180 (earlier versions replaced commas with semicolons)

### TXT Format

One RR interval per line (milliseconds, 3 decimal places). Compatible with tools like Kubios HRV.

```
832.031
780.273
815.430
...
```

### HTML Report

`generatePDFReport()` captures all seven Plotly charts as high-resolution PNG images (`scale: 10`) via `Plotly.toImage()`, then builds a self-contained HTML document in memory. Opened in a new tab with a `🖨️ Print / Save PDF` button that invokes `window.print()`.

Report sections:
- Session header (date, duration, sample count, data quality, tags)
- KPI cards (SRI, RMSSD, LF/HF, avg HR)
- Interpretation banner (auto-generated from SRI score)
- Signal overview charts (RR + Rolling RMSSD)
- Frequency & geometric charts (Spectrogram + Poincaré, 3:2 grid)
- HR + RMSSD/SDNN ratio charts
- SRI component breakdown
- Time domain metrics table (with reference ranges and clinical notes)
- Frequency domain metrics table
- Events table
- Session metadata table
- SRI reference scale
- Scientific references and disclaimer

### Bulk ZIP Download

`bulkDownloadSessions()` iterates all sessions that pass the current filter/sort state, generates a CSV or TXT file per session, and packages them into a single ZIP using JSZip. The ZIP filename includes today's date.

---

## Session History & IndexedDB

Database name: `PolarH10Monitor`  
Object stores: `sessions`, `ecg`, `subjects`, `protocols`  
Current version: **7** (v7 moved the stored ECG out of the session records into `ecg`)

The ECG of a session (130 Hz, Polar sensors) is kept in the `ecg` store in blocks of 65 536 samples under the key
`[sessionId, blockIndex]`; the session record only says how much there is (`ecgInfo: { fs, n }`). Listing sessions
(History, Analyze, Export, Subjects) therefore never reads ECG, and an auto-save rewrites only the block that received
new samples. `loadSession(id)` re-attaches the ECG as `session.ecg = { fs, t: Float64Array, v: Int32Array }`;
`deleteSession` / *Delete all* remove the blocks with the record. Opening the app on a version-6 database moves every
stored ECG to the new store once, sample for sample.

**Session record schema:**

```js
{
  id:               number,          // auto-increment primary key
  timestamp:        number,          // Date.now() at save time
  date:             string,          // ISO date string
  startTime:        number,          // calibrationStartTime or sessionStartTime
  duration:         number,          // seconds from timestamps array
  filename:         string,
  rrIntervals:      number[],        // clean RR intervals (ms)
  timestamps:       number[],        // clean timestamps (s)
  rawRRIntervals:   number[],
  rawTimestamps:    number[],
  eventMarkers:     object[],        // { time, type, annotation, label }
  annotations:      object[],        // same as eventMarkers (legacy alias)
  tags:             string[],
  stats: {
    samples:        number,
    avgRR:          number | null,
    rmssd:          number | null
  },
  sri:              number,
  sriComponents:    { rmssd, lfhf, hrRecovery },
  peakHR:           number,
  ecg:              null,            // since v7 the ECG is in the `ecg` store
  ecgInfo:          { fs, n } | null // its sampling rate and number of samples
  // … plus rawArrivals, calibrationSecs, device, artifactFilter, importedFrom, subject and protocol fields
}
```

**Auto-save** writes on an interval (`autoSaveInterval`). The first write creates a new record and stores its `id` in `currentSessionId`; subsequent writes use `objectStore.put()` to update in place.

On **disconnect**, a final save is triggered. On **reset**, `currentSessionId` is cleared so the next write starts a fresh record.

**Restore** (`restoreSession(id)`) loads a session, cleans data if from an old format, calculates SRI, and updates all charts and UI — without requiring a device connection.

---

## Chart Layout (GridStack)

GridStack is initialised in `initGrid()` with:
- 12-column grid
- Cell height: 70 px
- Draggable by `.chart-title` handle
- Resizable via `e,se,s,sw,w` handles

The layout is saved to `localStorage` (`cardioTraceGridLayout`) on every `change`, `resizestop`, and `dragstop` event. On load, the saved layout is restored; if none exists, the default layout applies.

**Default layout:**

| Chart | x | y | w | h |
|---|---|---|---|---|
| ECG Signal | 0 | 0 | 6 | 5 |
| RR Intervals | 6 | 0 | 6 | 5 |
| Rolling RMSSD | 0 | 5 | 6 | 5 |
| Poincaré Plot | 6 | 5 | 6 | 5 |
| HRV Spectrogram | 0 | 10 | 12 | 5 |
| Heart Rate + Zones | 0 | 15 | 6 | 5 |
| Vagal Proxy | 6 | 15 | 6 | 5 |

If GridStack fails to load from CDN, a CSS fallback grid (`fallback-grid` class) renders a 2-column static layout.

---

## Theming

CSS custom properties defined on `:root` (dark, default) and `[data-theme="light"]`:

| Variable | Dark | Light |
|---|---|---|
| `--bg-primary` | `#000` | `#f9fafb` |
| `--bg-secondary` | `rgba(17,24,39,0.4)` | `rgba(255,255,255,0.9)` |
| `--text-primary` | `#fff` | `#111827` |
| `--text-secondary` | `#9ca3af` | `#4b5563` |
| `--accent-primary` | `#6366f1` | (same) |
| `--accent-secondary` | `#ec4899` | (same) |
| `--accent-tertiary` | `#22d3ee` | (same) |

The theme toggle writes the current theme to `localStorage` under the key `theme` and calls `updateChartThemes()` which re-applies axis colours to all Plotly charts. The SRI gauge also detects the active theme and adjusts glow intensity, shadow opacity, and tick colours.

---

## Key Constants & Configuration

Defined at the top of `engine.js`:

```js
// BLE
PMD_SERVICE    = 'fb005c80-02e7-f387-1cad-8acd2d8df0c8'
PMD_CONTROL    = 'fb005c81-...'
PMD_DATA       = 'fb005c82-...'
HR_SERVICE     = '0000180d-...'
HR_MEASUREMENT = '00002a37-...'
BATTERY_SERVICE= '0000180f-...'
BATTERY_LEVEL  = '00002a19-...'

// Chart throttle
CHART_UPDATE_INTERVAL = 100  // ms between allowed chart updates per channel

// CWT
CWT_FS      = 4     // Hz — uniform interpolation rate
CWT_OMEGA0  = 6     // rad — Morlet wavelet central frequency
CWT_VOICES  = 32    // log-spaced frequency bins
CWT_F_MIN   = 0.005 // Hz
CWT_F_MAX   = 0.40  // Hz

// ECG buffer
maxSamples = 650    // ~5 s at 130 Hz

// IndexedDB
DB_NAME    = 'PolarH10Monitor'
DB_VERSION = 7
STORE_NAME = 'sessions'
ECG_STORE  = 'ecg'      // ECG blocks, key [sessionId, blockIndex]
ECG_CHUNK  = 65536      // samples per block

// Calibration: appSettings.calibrationSecs (default 8 s); the value used is stored per session
sessionCalibrationSecs  // s, live recording / restored session
```

---

## Customisation

Everything below persists automatically in `localStorage` (`cardioTraceSettings`, `theme`, `cardioTraceGridLayout`) and can be moved between devices with **Settings → Backup → Export / Import** (`cardiotrace-settings.json`). **Reset all** returns to factory defaults; saved sessions are never touched.

| Feature | Where | Notes |
|---|---|---|
| **Start any protocol at any time** | Record → Protocol → *Change* / *▶ Start* | While recording, choosing a protocol starts it immediately (a running one is replaced after a confirm and a `Protocol switched` marker is written). Chosen before connecting, it auto-starts when calibration ends. *▶ Start* restarts a stopped/finished protocol. |
| **Per-plot download** | ⬇ on each plot | PNG (white background by default, ×3), SVG, or CSV of the plotted values. |
| **Per-plot settings** | ⚙ on each plot | Colour, line width / point size, grid, Y axis (default / auto / fixed min–max), time window (all … 30 min), Poincaré ellipse & identity line, spectrogram colour scale. *Reset plot* restores defaults. Phones get a bottom sheet. |
| **Report contents** | Record → Export → ⚙ next to *Report*, or Settings → Display & Reports | Per-section switches (summary cards, each plot, each table, events, metadata, notes) with *All / Essentials / Charts / Tables* presets. Only selected plots are captured. Plot resolution ×4 (default) / ×6 / ×10. Disclaimer and references always stay. |
| **Stress Recovery Index on/off** | Settings → Display & Reports | Hides the SRI panel, history/export/summary columns, Analyze trend, monitor window and report parts, and skips the computation. Stored sessions keep any SRI already saved. |
| **Appearance** | Settings → Appearance | Accent colour (7 presets), theme (Dark / Light / Auto), density (Comfortable / Compact), corner radius, background effects, animations, white background on plot export. |

Implementation notes: accent colours and the corner radius are CSS variables (`--accent-*`, `--accent-rgb`, `--radius`) set by `applyAppearance()`; per-plot preferences live in `appSettings.chartPrefs[key]` (`CHART_META` lists the defaults) and are re-applied by `applyAllChartPrefs()` after every theme change; `reportOn(id)` is the single source of truth for report sections. Live surfaces (charts, stat cards, SRI panel) deliberately have **no `backdrop-filter`** — it is re-blurred on every Plotly repaint.

---

## Testing and verification

* [`tests/`](tests/README.md) — automated browser checks against a simulated Polar H10 (acquisition, link loss, protocols, exports, customisation, escaping, citation message, blocked storage, layout from 240 px to 3440 px), run with `python tests/run_tests.py` after `npm install` in `tests/`; and about 260 unit and edge-case checks of the parsers, artifact filters and metrics (malformed, extreme and random input), run with `node tests/unit_tests.mjs` (no install needed).
* **Performance tests** — `node tests/perf_tests.mjs` (time budgets and linear-scaling checks for the numerical code on a 2-hour recording; no install) and `python tests/perf_browser.py` (page weight, start-up, the five tabs with 40 stored sessions with ECG, opening a session, auto-save and live updates in headless Chromium). See [Performance](#performance).
* [`verification/`](verification/README.md) — numerical cross-check of the HRV indices against NeuroKit2 on a real recording and on synthetic series with a known LF/HF ratio.

### Changes that affect numerical output

These make the indices follow the standard definitions and agree with Kubios HRV / NeuroKit2 (see `verification/`). Values stored in sessions saved with earlier versions are not recomputed.

| Index | Before | Now |
|---|---|---|
| SDNN, and SD2 / vagal proxy that use it | population SD (÷ N) | sample SD (÷ N − 1) |
| Poincaré SD1 | RMSSD / √2 | SDSD / √2 (SDSD = SD of successive differences) |
| RR resampling for the wavelet transform | linear interpolation (attenuated HF; LF/HF ≈ 25 % too high on synthetic signals) | monotone cubic (PCHIP) interpolation |
| Wavelet band powers | unit-energy power summed with a frequency step | scale-rectified power with the Torrence & Compo (1998) Eq. 24 weights, in true ms² |
| LF/HF, band shares, SRI LF/HF component | follow from the two rows above | LF/HF now within +1 to +8 % of the true ratio on synthetic series |

## Performance

Measured in headless Chromium on a 2024 laptop (median of 3–5 runs; local server, so network time is not included).
"Before" is commit `aa269f3`.

| What | Before | After |
|---|---|---|
| Download on first visit (gzip: HTML, CSS, JS, libraries) | 1 234 KB | 561 KB |
| Page ready (engine initialised), empty history | 383 ms | 166 ms |
| Page ready, 30 stored sessions with ECG | 488 ms | 166 ms |
| History / Analyze / Export / Subjects tab, 60 one-hour sessions with ECG | 1 609 / 1 305 / 2 681 / 1 294 ms | 46 / 46 / 68 / 39 ms |
| Open a stored one-hour session | 879 ms | 147 ms |
| History badge refresh (after every auto-save) | 665 ms | 32 ms |
| Auto-save of a 2-hour live recording with ECG | 213 ms | 37 ms |
| JavaScript memory after browsing every tab (60 sessions) | 1 052 MB | 80 MB |
| Plotly redraws at start-up | 30 | 15 |
| Live notification redrawing all seven plots (2-hour recording) | 54 ms | 49 ms |

What changed:

* **ECG out of the session records** (database v7, see [Session History & IndexedDB](#session-history--indexeddb)): every list used to read every stored session *with its whole ECG* — tens of megabytes per refresh, and the History badge did so after every auto-save.
* **History badge and filters** use the store's count and the `tags` index instead of reading sessions.
* **Plotly cartesian bundle** (the same 2.27.0 release, only the trace types the app uses: 1.25 MB instead of 3.5 MB). The Poincaré plot is drawn with SVG markers instead of WebGL: pairs equal to within 1 ms (2 ms, … if needed) are drawn once, at most 2 000 points; SD1/SD2, the CSV download and the report use every beat.
* **JSZip** is fetched when the page is idle (or by the first ZIP export) instead of delaying start-up.
* **One redraw per plot** when the theme and per-plot settings are applied (`Plotly.update` instead of separate `relayout` + `restyle` calls), and no redundant empty redraws after creating the plots.
* The wavelet spectrogram finds its colour range with a typed-array sort.

The numerical code was already fast (wavelet LF/HF of a 2-hour recording ≈ 12 ms, SRI on a new beat ≈ 2 ms) and is unchanged; `tests/perf_tests.mjs` guards it.

## Known Bugs & Audit Notes

**Status: no known open bugs.** All 15 items from the original audit, the 21 defects of the 2026-11 maintenance review and the 13 of the 2026-12 second review are resolved or were found not to apply to the current code. `engine.js` also passes ESLint (`no-undef`, `no-redeclare`, `no-use-before-define`, `no-unused-vars`) with no implicit globals. Fixes were verified in headless Chromium against a mocked Polar H10 (link drop, calibration, reset, bursty ECG, slow IndexedDB).

### Original audit

| # | Item | Status | Resolution |
|---|---|---|---|
| 1 | `performSessionReset()` set `calibrationStartTime = Date.now()` | ✅ Fixed | Baseline is `null` when nothing is streaming; a live session restarts its axis; a reset during calibration leaves calibration untouched |
| 2 | `updateStats()` 1-minute window anchored to the last beat | ✅ Fixed | `recentWindowStats(sessionNowSeconds())` — anchored to the live clock; one implementation shared by stats, auto-save and disconnect |
| 3 | `generateMetadataHeader()` fell back to live arrays | ✅ Fixed | Stored sessions pass their own timestamps/events (two call sites were missing them and wrote the wrong duration); live globals only with `live: true` |
| 4 | `exportData()` dated files from `sessionStartTime` | ✅ Fixed | Uses `calibrationStartTime \|\| sessionStartTime`, the same baseline as the data |
| 5 | History table filters not wired | ⬜ Obsolete | The table modal no longer exists; the History-tab table shares the toolbar inputs |
| 6 | Rolling RMSSD eviction could go negative | ⬜ Not a bug | The `left < i` guard keeps `pairCount ≥ 0` |
| 7 | `calculateDataQuality()` returned a string | ⬜ Obsolete | Already returns a number |
| 8 | Stale `lastCWTResult` | ✅ Fixed | Cleared on reset, disconnect and restore; SRI reuses it only within 5 beats |
| 9 | ECG vs RR time reference | ✅ Fixed | Continuous 130 Hz sample clock on the RR reference (negative during calibration) |
| 10 | Lomb–Scargle precision with large absolute times | ✅ Fixed | Times are shifted to t₀ = 0 (error 0.8 % → 0.005 % at t ≈ 1.7·10⁹ s) |
| 11 | Leaked signal-quality `setInterval` | ✅ Fixed | Starts on connect, stops on disconnect |
| 12 | Touch double-fire on Connect / Mark Event | ⬜ Not present | There are no touch handlers; `click` only |
| 13 | Table tag filter populated only by `updateHistoryBadge()` | ⬜ Obsolete | One `tagFilter`, refreshed after every save; it now also keeps the user's selection |
| 14 | Auto-save `startTime` | ✅ Fixed | `calibrationStartTime \|\| sessionStartTime` |
| 15 | Calibration timeout race on reconnect | ✅ Fixed | The timer handle is stored and cleared on reconnect, reset and disconnect |

### Also found and fixed

Disconnect button skipped its confirmation · dropped BLE links were never saved · a disconnect during the first auto-save created a duplicate session · ECG samples overlapped under bursty delivery · theme attribute stored as the string `"null"` · mobile 1-column layout overwrote the saved desktop layout · charts redrew while the Record tab was hidden · History / Analyze / Export content clipped on narrow screens · History tag and subject filters reset on every auto-save · tags were inserted into HTML unescaped · `Math.min(...array)` overflow in the Poincaré plot · overlapping SRI animations · `Plotly.update` called with a misplaced argument in the spectrogram · fixed ×10 report resolution (~36 MB files) · unused locals and dead helpers removed.

### Maintenance review (2026-11)

Eight defects were found by a full code review, reproduced in headless Chromium and fixed; each is covered by a regression test in `tests/run_tests.py`.

| # | Defect | Fix |
|---|---|---|
| 16 | Renaming a stored session (and the SRI back-fill on restore) rebuilt the record through `saveSession()`: `stats.avgRR` / `stats.rmssd` became `null`, the date became "now" and SRI could be taken from the live session | New `updateSession(id, patch)` merges into the stored record |
| 17 | Deleting the protocol that was running left its timer throwing every second | The runner is stopped (with a `Protocol deleted` marker); it also guards against a missing protocol or an edited, shorter one |
| 18 | CSV header and HTML report always stated an 8 s calibration | The calibration actually used is stored with every session and written to the header and report (`not recorded` for older sessions) |
| 19 | Editing a subject reset `createdAt` and erased `notes` | The edit merges into the stored subject |
| 20 | Subject names with `"` broke the subject picker; names, session names, tags, protocol / phase names and annotations were inserted unescaped in several templates and in the report | `escapeHTML()` everywhere; no user text inside inline `onclick` handlers |
| 21 | The 6 s timer of the "Protocol complete" banner hid the runner of a protocol started right after | Timer handle stored, cleared on start, and it never hides a running protocol |
| 22 | HR packets with the Energy Expended flag (0x08) produced a false RR value; a malformed trailing byte threw a `RangeError` | Parser follows the Heart Rate profile layout and ignores incomplete fields |
| 23 | `Math.min(...array)` still used in session metrics and the report (stack overflow at ~200 000 beats) | `reduce` |
| 24 | `calibrationStartTime` survived a disconnect, so a session restored afterwards was exported (header, file name, report) with the date of the previous live recording | Cleared on disconnect and on restore |
| 25 | Deleting a subject left its sessions pointing at the deleted id: they disappeared from every subject filter, including *Anonymous* | Sessions are unassigned (`subjectId: null`, name kept as label) |
| 26 | Deleting the session being recorded (or *Delete all*) only lasted until the next auto-save re-created it | The live session cannot be deleted; *Delete all* keeps it and says so |
| 27 | Events marked during calibration were stamped 0 s | Negative time on the RR clock, as for the ECG |
| 28 | The HTML report described the spectrogram as *linearly* interpolated with indigo/pink boundary lines, the whole-recording RMSSD as a 1-min value, and the rolling windows as 1 min regardless of the setting | Text matches the computation (PCHIP, dotted lines, whole recording, configured window) |
| 29 | Export and Comparison selections kept ids of deleted sessions (wrong "N selected" count, slots of the 6-session limit used) | Pruned on render |
| 30 | An auto-save still in flight during a live *Reset* re-attached the pre-reset record, which the new data then overwrote | Session generation counter; the final save on disconnect only reuses an id from the same recording |
| 31 | History, Subjects, Analyze (Trends, Summary) and the Export table showed `stats.rmssd` / `stats.avgRR` — the **last minute** before the save — while the aggregate CSV/JSON used the whole recording | All stored-session views use whole-recording metrics (`sessionMetrics()`, cached); Summary SDs are sample SDs; Trends plot the real start time, so same-day sessions no longer stack |
| 32 | `formatDate()` counted 24-h blocks: a session at 23:59 yesterday showed as "Today" | Calendar days |
| 33 | Without IndexedDB (blocked storage, some private modes) initialisation stopped half-way: no grid layout, no gauge, no settings | The app initialises, warns that sessions will not be auto-saved, lists are empty and writes fail with a clear message; `onblocked` / `onversionchange` handled |
| 34 | A connection failing after `gatt.connect()` left the strap linked and streaming with no session | The link is closed on failure |
| 35 | Artifact-filter lock-out: one plausible-but-wrong accepted interval made every later normal beat fail the Δ test (40 of 41 beats rejected, data quality 2.4 % in a test) | Re-anchoring rule 3 (see *Calibration & Artifact Rejection*); live and batch cleaning share one implementation |
| 36 | All RR intervals of one Bluetooth notification shared one time stamp (duplicated times in CSVs, events attached to the wrong beat of the packet) | Beats dated by cumulative RR back from the arrival time, clamped to be non-decreasing and ≥ 0 |

Also changed: CSV fields are quoted as in RFC 4180 and events are attached to the nearest beat (previously an event could be written twice or dropped); the five CSV writers share one implementation; settings read from storage or an imported file are range-checked; a failed final save on disconnect is reported to the user; the Comparison view's rolling RMSSD is O(n) instead of O(n²); ZIP entries with equal names no longer overwrite each other and file names contain no `:`; protocol phases must last longer than 0 s.

The History table's row checkboxes drive a selection bar: download (ZIP), re-clean or delete the ticked sessions (the session being recorded is never deleted).

### Second review (2026-12)

Found by a code review plus random-input testing of the parsers and filters (`tests/unit_tests.mjs`); each is covered by a test.

| # | Defect | Fix |
|---|---|---|
| 37 | `NaN` passed the 250–2000 ms range test as the **first** beat of a recording or import, and then became the reference for every later beat | Non-numbers are rejected before the range test |
| 38 | RR values stored as text (hand-edited JSON) were concatenated instead of added in the automatic (Lipponen) correction; `null` / empty values became 0 | Values are converted to numbers first; invalid ones become `NaN` and are rejected |
| 39 | A truncated or corrupt Garmin FIT file could stop the import with a raw "Offset is outside the bounds of the DataView" error, losing the intervals read before the damage | Records are bounds-checked; the intervals before the damage are kept and the file is reported as truncated |
| 40 | A 0 ms value in a stored session made the mean heart rate infinite | Heart rate only from positive intervals |
| 41 | `formatDuration()` showed `NaNs`, negative or fractional durations | Whole seconds, invalid input shown as 0 s |
| 42 | With site storage blocked by the browser (strict privacy settings), reading the theme or layout threw and the app stopped initialising | All `localStorage` access goes through `lsGet` / `lsSet` / `lsRemove`, which fail quietly |
| 43 | An imported settings file could store any text as the theme or layout; a file containing `null` gave a cryptic error | Theme and layout are validated; unusable files get a clear message |
| 44 | Deleting an event of a restored session removed the event at the same position in another list, which could be a different event | The matching event is removed |
| 45 | An annotation containing ` \| ` was split when a CardioTrace CSV was imported back | With one event on a beat the whole annotation is kept |
| 46 | Exporting a stored session with fewer beat times than intervals threw | Missing times are left empty |
| 47 | Opening a session deleted in another tab failed silently; very old sessions without beat times opened empty; a short table with a 1, 2, 3 row-number column could be imported as RR in seconds | A message is shown; beat times are rebuilt from the RR sum; row counters are never taken as RR |

### Notes (not bugs)

- **Lomb–Scargle PSD is not used by the UI.** `calculatePSD()`, `lombScarglePeriodogram()`, `smoothSpectrum()` and `integrateBandPower()` are kept as tested utilities but nothing calls them: the spectrogram, the LF/HF value and the SRI all use the Morlet CWT. Keep this in mind when describing the software in publications.
- `const status` shadows the browser's `window.status`; harmless, and left as is because it is used throughout.
- Time stamps follow the host clock at notification arrival (BLE latency and jitter of up to ~1 s remain); within a notification beats are spaced by their RR intervals. Event markers use the same clock.
- The per-plot CSV download contains the plotted (display-decimated) values, as documented; use the session CSV for the full series.

---

## iOS / Mobile Notes

The Web Bluetooth API is **not available** on any iOS browser (Safari, Chrome for iOS, Firefox for iOS) due to WebKit restrictions. CardioTrace will display an alert and abort connection on those platforms.

For **export on iOS**, the app falls back to the [Web Share API](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/share) when `navigator.share` is available, allowing the user to save the file via the system share sheet (Files, Notes, AirDrop, etc.). If neither share nor clipboard is available, a plain-text alert is shown.

---

## Contributing

The codebase is intentionally framework-free. When adding features, maintain this principle:

- **Keep all logic in `engine.js`** — the separation between structure (`index.html`), presentation (`style.css`), and behaviour (`engine.js`) should remain clean.
- **No implicit globals** — always `let`/`const` for new state (`engine.js` currently lints clean for `no-undef`).
- **Throttle chart updates** — all Plotly `update` calls that fire from BLE callbacks must go through `shouldUpdateChart()` or an equivalent guard.
- **Maintain dual array invariant** — every interval written to `rrIntervals[]` must also exist in `rawRRIntervals[]`; never append to one without the other in the same code path.
- **Calibration safety** — always check `!isCalibrating && calibrationStartTime` before storing data or computing stats from live BLE events.
- **Clear `lastCWTResult`** on reset and disconnect before any new SRI calls can run.

---

## License

| What | License |
|---|---|
| Code (application, tests, verification scripts) | [MIT](LICENSE.md) |
| Published article ([`manuscript/technologies-14-00864.pdf`](manuscript/README.md)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Data of the article ([`manuscript/raw_data/`](manuscript/raw_data/README.md): anonymized two-strap RR series) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

---

*Made with ❤️ by [Matías Castillo-Aguilar](https://github.com/matcasti)*


## Revision round 1 (MDPI *Technologies*, 2026-12)

Changes made in response to the reviewers (the comments and responses are in the repository history: `manuscript/peer-review/round-1/` at commit `68017c0`; the published article is in [`manuscript/`](manuscript/README.md)):

- **Beat timing:** beats are re-timed on every auto-save / export by aligning the cumulative-RR timeline to the arrival times of the notifications (`refineBeatTimes()`, lower envelope over ±15 s, split where intervals are missing). Arrival times are stored per interval (`rawArrivals`). Median error in simulation 65 ms vs 552 ms before (`verification/timing_simulation.py`).
- **Artifact default:** 20 % of the preceding accepted interval (`verification/artifact_sensitivity.py`: the former 300 ms default let premature beats through). Existing users keep the rule they chose.
- **pNN50** uses the Task Force denominator (number of NN intervals); identical to NeuroKit2.
- **ECG** from Polar sensors is stored with the session (`ecg: { fs, t, v }`) and exported as a separate CSV (*ECG file* switch; also in ZIP exports). The ECG clock only re-syncs forward, so stored sample times never overlap.
- **SRI** is off by default, shown in neutral bands, without validation claims; the report has no reference ranges, clinical notes or recommendations; "Vagal proxy" renamed *RMSSD/SDNN ratio*.
- **Security:** CDN libraries carry Subresource Integrity hashes; report and monitor windows no longer load web fonts from a third party, so the libraries are the only network requests.
