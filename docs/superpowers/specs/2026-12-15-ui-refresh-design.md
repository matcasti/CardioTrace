# CardioTrace Web — interface refresh (design)

Approved 2026-12-15. Branch `perf-and-ui-refresh`, after the performance round (commit `35b7e6f`).

## Intent

Make the app easier to find your way around and more professional-looking for researchers who record and review HRV
sessions, without changing what it does. Today the giant gradient title pushes navigation down ~150 px, the Record tab
shows a guide and three control panels before any data, icons are mixed emoji, most labels and buttons are all caps,
tertiary grey on black is at the edge of legible contrast, and empty states give little guidance.

## Goals

- **Navigation:** a compact sticky top bar — small logo, the five tabs as the primary navigation (real ARIA tablist,
  arrow / Home / End keys), and on the right Cite, Settings, Theme and Cinema as labelled icon buttons.
- **Record tab:** live numbers and plots visible without scrolling on a laptop. A session strip holds the status
  (not connected / calibrating / recording with time), the primary action (Connect, or Disconnect), Mark event, and
  subject, protocol and tags as compact chips; export actions stay grouped in one card.
- **Visual direction:** "laboratory instrument" — calm slate dark theme (not pure black), one accent (the user's
  accent preset), sentence-case labels, tabular numerals for live values, a consistent inline-SVG icon set for the
  navigation and primary actions, a 4/8 px spacing scale, three radii, one type scale. The light theme gets the same
  care. System font stack only (no web fonts: no extra network request, and the "no other network requests" statement
  stays true).
- **States:** empty states with the action that fills them (History, Analyze, Subjects, Export), a loading state while
  lists load, toasts that never cover an open dialog, and the event list of an opened saved session reachable (view and
  delete) through the Events button.
- **Accessibility:** WCAG 2.1 AA contrast for text in both themes, visible focus rings, accessible names on icon-only
  buttons, `prefers-reduced-motion` honoured.

## Non-goals

- No change to recording, signal processing, storage, exports, reports or settings semantics.
- No build step, no framework, no new runtime dependency or web font.
- No change to the manuscript.

## Anti-goals (a failure even if it works)

- Any element id, test hook or data flow removed or renamed so that a feature or test silently breaks.
- Clipped or overflowing content at any of the tested widths (240–3440 px).
- Measurably slower start-up or live updates (the performance tests must still pass), or blur effects on surfaces that
  repaint with live charts.

## Constraints

- Static files only (`index.html`, `style.css`, `engine.js`); every existing id is kept.
- Existing behaviour tests (`tests/run_tests.py`) stay green; the three that failed before the refresh are fixed:
  the citation "Copied!" text (all-caps buttons), the toast covering the citation dialog, and deleting an event of a
  restored session (list unreachable).
- Theme, accent presets, density, radius, effects and motion settings keep working.

## Approaches considered

1. **Re-skin plus targeted restructuring (chosen):** new design tokens and component styles, compact header, a
   reorganised Record control area, better states; all ids kept. Large visible gain with contained risk.
2. **Full restructure** (side navigation, a step-by-step recording wizard): larger change in how the app is used,
   high risk for the existing flows and tests.
3. **Polish only** (colours, type, contrast): low risk, but the navigation and Record-tab problems remain.

## Left to the builder

Exact colours and sizes within the direction above, icon drawings, how the existing CSS is reorganised (new visual
layer vs. editing in place), and the wording of empty states, as long as goals, constraints and anti-goals hold.
