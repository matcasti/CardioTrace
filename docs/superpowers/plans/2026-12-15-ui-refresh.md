# Interface refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A clearer, calmer, accessible CardioTrace interface (compact navigation, data-first Record tab, consistent visual layer, useful states) with every feature, id and data flow intact.

**Architecture:** Static app, no build step. `index.html` keeps every id; markup changes are limited to the header/tab bar, the Record control area and icons. `style.css` gets new design tokens and a final "refresh layer" section that restyles components (later rules win; no `!important` added). `engine.js` only gains tab keyboard/ARIA handling, empty/loading states and the review mode of the Events panel.

**Tech Stack:** HTML, CSS custom properties, vanilla JS, Plotly 2.27 (cartesian), GridStack 8.4; tests with Playwright (Python) and Node.

**Spec:** `docs/superpowers/specs/2026-12-15-ui-refresh-design.md`

## Global Constraints

- Every existing element id is kept; tests select by id and by `.session-action-btn.open`, `.tag-chip-remove`, `.annotation-item`, `.annotation-delete`, `.ct-btn[data-act]`, `.sri-container`, `.subject-option`.
- `#status` contains only the status text (tests compare its whole text).
- System font stack only; no new network request, library or web font.
- No `backdrop-filter` on surfaces that hold live charts, stats or the SRI panel.
- Text contrast ≥ 4.5:1 (≥ 3:1 for ≥ 18.66 px bold / 24 px) in both themes; visible `:focus-visible` ring on every control.
- `prefers-reduced-motion` and the existing *Animations* / *Background effects* settings switch motion and ambient effects off.
- No overflow from 240 px to 3440 px (existing layout test).
- Performance tests (`tests/perf_tests.mjs`, `tests/perf_browser.py`) still pass.

## Design tokens (dark / light)

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg-primary` | `#0d1319` | `#eef2f5` | page |
| `--surface-1` | `#141c24` | `#ffffff` | cards, bars |
| `--surface-2` | `#1a2430` | `#f4f7f9` | inputs, raised rows |
| `--line` | `#263240` | `#d8e0e7` | hairlines |
| `--text-primary` | `#e8eef4` | `#121a22` | text |
| `--text-secondary` | `#a9b6c3` | `#44525f` | secondary text |
| `--text-tertiary` | `#8b98a6` | `#5b6874` | captions (≥ 4.5:1 on surfaces) |
| `--live` / `--warn` / `--ok` | `#ef5b5f` / `#f2a93b` / `#3fb97b` | `#d93036` / `#a86200` / `#1f8a54` | status lights |

Type: `system-ui` stack; scale 12 / 13 / 14 / 16 / 20 / 28 px; numbers `font-variant-numeric: tabular-nums`; labels sentence case (no `text-transform: uppercase` anywhere). Radii: 6 (controls), 10 (cards), 14 (drawers). Spacing: 4 / 8 / 12 / 16 / 24 / 32.

Memorable element (the one bold choice): the Record "front panel" — status light, status text and a large tabular session clock in one strip, like the face of a recorder. Everything else stays quiet.

Layout (≥ 1024 px):

```
[♥ CardioTrace  Record History Analyze Subjects Export ............ ❝ ⚙ ◐ ⛶ ]  sticky bar
[● Connected  00:12:41 | Connect  Disconnect  Mark event  Reset ] [Subject][Protocol][tags]   session strip
[guide banner — only when nothing is shown]
[ HR | RMSSD 1 min | RR intervals | Avg RR 1 min ]
[ SRI panel (optional) ]
[ plots grid ]
[ Export card (name, download/copy, report, artifacts, toggles) ]
```

## Review Focus

1. Light theme: every new token readable and focus rings visible on white — check screenshots of all tabs in light.
2. Phone widths (240–390 px): the top bar wraps into logo + icons / scrollable tabs without overflow — layout test.
3. Keyboard only: Tab reaches tabs, arrows move between tabs, Enter/Space activates, Escape closes drawers — tested in Task 1.
4. A persistent error toast while a drawer is open must not block the drawer's buttons — tested in Task 4 (existing storage-blocked test).
5. Opened saved session: Events lists its events, allows deletion, never adds an event with a live time — tested in Task 4.

---

### Task 1: Compact top bar and accessible tabs

**Files:** Modify `index.html` (header, `#tabBar`), `engine.js` (`switchTab`, new `initTabKeyboard()`), `style.css`; Test: `tests/run_tests.py` (new `ui_refresh_navigation`).

**Interfaces:** Produces `initTabKeyboard(): void` (called once at start-up), tab buttons with `role="tab"`, `aria-selected`, `aria-controls="tab-<name>"`, `tabindex` 0 on the active tab and -1 on the others; panels with `role="tabpanel"`.

- [ ] Write `ui_refresh_navigation`: header height ≤ 72 px at 1280×800; `#tabBar` has `role=tablist`; ArrowRight from Record focuses and opens History (`currentTab == 'history'`, `aria-selected == 'true'`); End opens Export; every header icon button has an accessible name; no `text-transform: uppercase` in computed style of `.btn`, `.section-title`, `.stat-label`.
- [ ] Run it: FAIL.
- [ ] Replace the hero header with a single bar (logo mark + name left, tabs, icon buttons right); inline SVG icons for tabs and header buttons with `aria-hidden`, buttons with `aria-label`; `switchTab` updates ARIA; arrow/Home/End handling in `initTabKeyboard()`.
- [ ] Run it and `responsive_layout_without_overflow`: PASS.
- [ ] Commit.

### Task 2: Visual layer (tokens, components, both themes)

**Files:** Modify `style.css` (token blocks, remove all `text-transform: uppercase`, append refresh layer), `engine.js` (chart axis colours read the new tokens in `updateChartThemes`). Test: screenshots of the five tabs in dark and light at 1440×900 and 390×844; `cite_message_at_startup` ("Copied!").

- [ ] Run `cite_message_at_startup`: FAIL (uppercase).
- [ ] Apply the token table; restyle buttons, inputs, cards, stat cards, tab bar, drawers, chart cards, tables, chips, toasts with the scale above; ambient gradient/noise only when *Background effects* is on and at low opacity.
- [ ] Run `cite_message_at_startup` and the layout test: PASS; review screenshots against the spec.
- [ ] Commit.

### Task 3: Record front panel

**Files:** Modify `index.html` (`#controlsPanel`: Connection + Recording become one session strip; Export card follows the plots), `style.css`. Test: new `ui_refresh_record_layout`.

- [ ] Write the test: at 1440×900 with a seeded 10-min session opened, the top of `#chartsGrid` is above 900 px (plots visible without scrolling) and `.stats-grid` is above 600 px; `#status`, `#recordingTimer`, `#connectBtn`, `#timestampBtn`, `#changeSubjectBtn`, `#changeProtocolBtn`, `#tagInput` are inside `.session-strip`.
- [ ] Run: FAIL.
- [ ] Move the markup (ids unchanged); Cinema mode still hides the whole control area.
- [ ] Run it, `ux_context_and_navigation`, `protocols_any_time`, layout test: PASS.
- [ ] Commit.

### Task 4: States, toasts and events of saved sessions

**Files:** Modify `engine.js` (`renderHistory`, `renderHistoryTable`, `renderSubjects`, `renderExportTab`, Analyze empty state, `notify` host, `restoreSession`, `performSessionReset`, `openEventTypePanel`), `style.css`; Test: `tests/run_tests.py` (`restored_session_event_deletion` opens the panel through `#timestampBtn`; new `ui_refresh_states`).

- [ ] Write `ui_refresh_states`: with no sessions, History shows "No sessions yet" with Import and Record actions; with a tag filter that matches nothing it shows "No sessions match these filters" and a Clear filters button that clears them; Subjects empty state has an Add subject button that opens the form; a persistent toast does not intercept a click on `#citeDoneBtn`.
- [ ] Change `restored_session_event_deletion` to click `#timestampBtn` before deleting; run both: FAIL.
- [ ] Implement: `#timestampBtn` enabled while a saved session is shown, labelled Events; the panel hides the event-type selector and note input when not live (`.event-panel--review`); toasts sit under the drawers' layer while a drawer is open (`body:has(.modal-panel.active)`); lists set `aria-busy` while loading.
- [ ] Run them and the full suite: 100 % pass.
- [ ] Commit.

### Task 5: Verification and hand-over

- [ ] Run `node tests/unit_tests.mjs`, `node tests/perf_tests.mjs`, `python tests/perf_browser.py`, `python tests/run_tests.py`: all pass.
- [ ] Screenshots of every tab (dark, light, phone) reviewed; fix what reads wrong.
- [ ] README "User Interface Guide" updated for the new header, front panel and Events; commit.
