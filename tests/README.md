# Automated tests

Headless-Chromium tests (`run_tests.py`) that drive the real application against a **simulated Polar H10**
(`navigator.bluetooth` is replaced by a mock that can inject Heart Rate and ECG notifications, drop the link, and
record writes to the PMD control point). No hardware and no internet connection are needed.

```bash
cd tests
npm install                          # test-only copies of Plotly 2.27.0 (cartesian bundle), GridStack 8.4.0 and JSZip 3.10.1
pip install playwright && playwright install chromium
python run_tests.py                  # exit code 0 = all checks passed
```

**Unit and edge-case tests** (`unit_tests.mjs`) need only Node.js — no browser, no install. They load `engine.js` with a
stand-in for the page and call the parsers, artifact filters, metrics, exports and settings code directly, with
malformed (`NaN`, ±∞, 0, `null`, text), extreme (constant, all out of range, 300 000 beats) and random input
(3 000 random text files and 3 000 random FIT-like files):

```bash
node tests/unit_tests.mjs            # exit code 0 = all checks passed
```

**Performance tests** guard the speed-ups of 2026-12 (see *Performance* in the main README). Budgets are several times
the time a 2024 laptop needs, so they catch regressions without failing on slower machines; the structural checks
(page weight, which Plotly bundle is loaded, number of start-up redraws, no ECG read when listing sessions, only the
newest ECG block rewritten by auto-save, linear scaling of the numerical code) do not depend on the machine:

```bash
node tests/perf_tests.mjs            # numerical code on a 2-hour recording (no install); --report prints timings only
python tests/perf_browser.py         # headless Chromium: start-up, tabs with 40 stored sessions, auto-save, live updates
```

| Area (unit tests) | What is checked |
|---|---|
| Citation | reference text and DOI match the MDPI article; BibTeX is well formed; "Don't show at start-up" is remembered and reversible |
| Artifact filter | invalid values never reach the clean series with any method and correction; a `NaN` first beat does not poison the reference; numeric text is read as numbers; constant, empty, 1- and 2-beat and alternating series; injected ectopic pairs are flagged; inconsistent stored times are rebuilt; 30 000 beats in under 4 s; old sessions without beat times |
| Timing and metrics | beat times within a packet; envelope alignment with invalid intervals; metrics on 0, 1 and 300 000 beats and with a 0 ms value; hand-computed RMSSD, SDNN, pNN50; Poincaré, SRI and wavelet spectrum on constant series; 0.1 Hz goes to LF and 0.25 Hz to HF |
| Files | one-value-per-line, seconds, decimal commas, BOM, CR / CRLF, CSV / TSV / semicolon / space tables, comments, junk lines, row counters; random text only gives positive finite values or a clear error; CardioTrace CSV round trip with quotes, commas, line breaks and ` \| ` in annotations; FIT little / big endian, padding, truncation in a definition, random bytes |
| Settings and storage | corrupted settings fall back to valid values; unknown theme; everything keeps working when the browser blocks storage |

| Area | What is checked |
|---|---|
| Acquisition | connection and calibration; ECG start through `writeValueWithResponse` (the mock rejects the deprecated `writeValue`); disconnect confirmation; **link loss saves the session**; continuous 130 Hz ECG time stamps under bursty delivery; reset and reconnect during calibration; no duplicate session when disconnecting during a slow auto-save |
| Protocols and events | a protocol can be started, replaced (with confirmation) and restarted at any time; phase markers are written automatically |
| Customisation | optional SRI (hidden and not computed when off); appearance and per-plot settings persist; settings export / import / reset; PNG, SVG and CSV plot downloads |
| Export and history | report contains only the selected sections; exported header of a **stored** session describes that session; history filters survive auto-save refreshes; user-supplied tags are escaped |
| Maintenance regressions | renaming a stored session keeps its date and statistics; subject edits keep `createdAt` / notes; deleting the running protocol stops it cleanly; a completion banner cannot hide the next protocol; HR parser handles the Energy Expended flag and malformed packets; CSV header states the real calibration; RFC 4180 quoting and one row per event; no stack overflow on 200 000 beats; names with quotes or markup are escaped; restored sessions are dated by their own start; deleting a subject unassigns its sessions; the live session cannot be deleted; events during calibration get negative times; a late auto-save cannot re-attach a reset session; calendar-day dates; whole-recording metrics in Analyze; the app works without IndexedDB; a half-failed connection closes the link; the artifact filter re-anchors after a wrong reference beat, still rejects ectopic pairs, and live and batch cleaning agree; beats within one notification get distinct, monotonic times |
| Other RR sources | device name and sensor type stored and exported; notices for HR-only devices, missing ECG and pulse-derived (PPG) data; import of one-value-per-line files (ms, s, decimal comma), CSV / TSV tables and CardioTrace CSV (lossless round trip); invalid files reported |
| Artifact options | live % and running-median methods; the filter is fixed per recording and stored / exported; retrospective Δ, %, centred-median and automatic (Lipponen & Tarvainen) methods flag injected ectopic beats; correction preserves duration; panel preview, apply to the shown session, batch re-clean from Export, reversible; the live session cannot be re-cleaned |
| Interface | get-started guide when empty; saved-session banner with Close (no confirmation); Open buttons in History; no "0" badge; Export select-all enables bulk actions; messages are toasts, not alert dialogs |
| Edge cases | every artifact method on empty, 1- and 4-beat, constant, all-out-of-range, NaN / ∞ / 0 and time-mismatched series; 60 000-beat automatic correction under 1.5 s; corrupted retrospective settings; space-separated imports; re-cleaning with inconsistent raw times; deleting the open session |
| History selection & FIT | ticked rows: download exactly those, delete only those, header box selects all; FIT files built byte by byte per the FIT protocol (little / big endian, developer fields, compressed timestamps, 0xFFFF padding, with / without session message, no HRV, truncated) |
| Revision round 1 | ECG stored and exported with monotonic times; Task-Force pNN50; Subresource Integrity on all CDN libraries; default 20 % artifact rule; envelope alignment removes the in-sensor waiting time; SRI off by default; report without clinical claims |
| Layout | no clipped or overflowing content on any of the five tabs at ten viewport sizes from 240 px to 3440 px |
| Citation message (2026-12) | shown at start-up with the MDPI reference and DOI link; Copy citation and Copy BibTeX fill the clipboard; Continue, Escape and the background close it; "Don't show this at start-up" persists and is reversible; the ❝ button reopens it; it fits and can be closed from 240 px to 3440 px |
| Second review (2026-12) | the app starts, shows the message and records with site storage blocked; broken or tampered settings files give a clear message and store no invalid theme or layout; deleting an event of a restored session removes that event; opening a deleted session shows a message; stored sessions with missing fields or a 0 ms value open, export and summarise |
| Performance round (2026-12) | a version-6 database with the ECG inside the session records is upgraded to version 7 with the ECG identical sample by sample; deleting a session deletes its ECG blocks |
| Interface refresh (2026-12) | tabs work from the keyboard; the Record session strip holds status, clock, actions and context, with numbers and plots above the fold; empty states lead to the next action; a saved session's events can be reviewed; toasts never block a drawer; on phones Analyze replaces its empty state once sessions exist, the Export list stays visible below the stacked actions, and long names never push content or the top-bar buttons off screen; the session strip and export card share one height and the plot cards line up with the other blocks; all 7 accents in both themes keep button text and accent text ≥ 4.5:1; Escape closes any drawer; the heart-rate plot follows the data |

The tests use only the browser; the numerical accuracy of the HRV indices is checked separately in
[`../verification/`](../verification/README.md).
