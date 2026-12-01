# Numerical verification of the HRV indices

`compare_neurokit2.py` runs CardioTrace's **own** index functions (`app_indices.js` loads them verbatim from
`../engine.js` and executes them in Node) and compares the results with [NeuroKit2](https://github.com/neuropsychology/NeuroKit)
on (A) a real recording, (B) the same recording's spectrum, and (C, D) synthetic RR series with a known LF/HF ratio.

```bash
pip install numpy pandas neurokit2        # NeuroKit2 0.2.13 was used for the results below
python verification/compare_neurokit2.py  # prints the tables and writes verification/results.json
```

## Results (NeuroKit2 0.2.13, 10 µs peak resolution)

**A. Time-domain and Poincaré indices, 983 beats (10.4 min; `manuscript/raw_data/cardiotrace.txt`)**

| Index | CardioTrace | NeuroKit2 | Difference |
|---|---|---|---|
| Mean NN (ms) | 634.4438 | 634.4438 | < 0.0001 % |
| SDNN (ms) | 56.3245 | 56.3245 | < 0.0001 % |
| RMSSD (ms) | 18.1988 | 18.1987 | 0.0006 % |
| pNN50 (%) | 2.0367 | 2.0346 | 0.10 % ¹ |
| Poincaré SD1 (ms) | 12.8751 | 12.8750 | 0.0006 % |
| Poincaré SD2 (ms) | 78.6074 | 78.5745 | 0.04 % |

¹ NeuroKit2 divides the number of successive differences > 50 ms by the number of intervals (983), CardioTrace by the number of differences (982).

**B. Spectral indices, last 300 s of the same recording (489 beats; non-stationary recovery segment)**

| | CardioTrace (Morlet CWT) | NeuroKit2 (Welch) |
|---|---|---|
| VLF / LF / HF share (%) | 26.6 / 68.5 / 4.9 | 17.6 / 77.3 / 5.1 |
| LF/HF | 14.0 | 15.2 |

**C. Synthetic series, LF (0.10 Hz) and HF (0.25 Hz) sinusoids, 300 s, 5 noise seeds per row. Error of the estimated LF/HF relative to the true power ratio (mean ± SD, %)**

| True LF/HF | CardioTrace (CWT) | NeuroKit2 (Welch) |
|---|---|---|
| 0.25 | +8.1 ± 4.4 | +1.0 ± 6.8 |
| 1 | +6.7 ± 3.0 | −0.1 ± 5.0 |
| 4 | +4.7 ± 2.4 | +1.0 ± 3.4 |
| 16 | +1.2 ± 2.6 | −0.8 ± 3.6 |

**D. Dependence on mean heart rate (true LF/HF = 1):** CWT 1.05 / 1.07 / 1.12 and Welch 1.01 / 1.00 / 1.07 for mean RR of 700 / 850 / 1000 ms.

## What this shows, and what it does not

* Time-domain and geometric indices agree with NeuroKit2 to within rounding (definitions: SDNN and SDSD are sample standard deviations).
* The wavelet band variances are accurate on exact uniform signals (1–3 % of the true variance); on RR series the remaining
  positive LF/HF bias of about +1 to +8 % comes from the interpolation and band-edge effects of the wavelet method.
  Before the corrections described in the README (linear → monotone-cubic interpolation) the bias was about +25 %.
* LF/HF from a wavelet transform and from a Welch periodogram are different estimators; on non-stationary real data they can differ by ≈ 8 %
  (B). Neither is a measure of sympathovagal balance.
* This is a **technical** verification on one recording and synthetic signals; it is not a clinical validation.


## Artifact detection and correction (`compare_artifacts.py`)

```bash
python verification/compare_artifacts.py   # writes verification/artifact_results.json
```

CardioTrace's automatic method (Lipponen & Tarvainen 2019, `app_artifacts.js` loads the functions verbatim from
`../engine.js`) against NeuroKit2 0.2.13 `signal_fixpeaks(method="kubios")`, on the real recording and on
eight synthetic series (600 beats with respiratory and Mayer waves, 12 injected artifacts each: ectopic, missed,
extra and long beats). Peaks at 1000 Hz. First-pass detections per class must be identical; the iteratively corrected
peaks must agree within 1 sample (NeuroKit2 truncates moved peaks to integer samples).

| Case | Ectopic | Missed | Extra | Long/short | Detections | Max peak difference (samples) |
|---|---|---|---|---|---|---|
| real recording (1002 beats) | 0 | 0 | 0 | 3 | identical | 0.50 |
| synthetic #1 (12 injected artifacts) | 3 | 3 | 3 | 9 | identical | 0.75 |
| synthetic #2 (12 injected artifacts) | 3 | 3 | 3 | 8 | identical | 0.50 |
| synthetic #3 (12 injected artifacts) | 3 | 3 | 3 | 9 | identical | 0.75 |
| synthetic #4 (12 injected artifacts) | 3 | 3 | 3 | 10 | identical | 0.75 |
| synthetic #5 (12 injected artifacts) | 4 | 3 | 3 | 10 | identical | 0.75 |
| synthetic #6 (12 injected artifacts) | 3 | 3 | 3 | 9 | identical | 0.50 |
| synthetic #7 (12 injected artifacts) | 3 | 3 | 3 | 9 | identical | 0.75 |
| synthetic #8 (12 injected artifacts) | 3 | 3 | 3 | 9 | identical | 0.75 |

The long/short counts exceed the 3 injected long beats: beats next to an injected artifact can also be classified as long/short — by both implementations alike.


## Timing of beats and event markers (`timing_simulation.py`)

```bash
python verification/timing_simulation.py   # writes verification/timing_results.json
```

Controlled simulation with known beat and event times (20 × 12-min recordings per scenario; nominal, jittered, bursty
and lossy Bluetooth delivery). Compares three time-stamping rules, all run with the app's own functions in a browser:
one stamp per notification (submitted version), within-notification reconstruction (live display) and envelope
alignment (stored data). Part B runs the nominal scenario end to end through `handleHRData` and `addEventMarker`.

## Sensitivity to the artifact settings (`artifact_sensitivity.py`)

```bash
python verification/artifact_sensitivity.py   # writes verification/artifact_sensitivity.json
```

Share of intervals flagged and RMSSD / SDNN error for the live rules (150, 300, 500 ms; 20 %; running median) and the
automatic method, on the real recording, on resting series with 1 % and 3 % injected artifacts, and on artifact-free
paced breathing with very large respiratory sinus arrhythmia (20 seeds per synthetic condition).
