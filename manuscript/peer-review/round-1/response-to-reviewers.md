---
title: "Response to the reviewers"
subtitle: "Manuscript technologies-4691428 — CardioTrace: an open-source browser-based platform for real-time RR interval acquisition and event annotation in public health and environmental heart rate variability research"
---

Dear Editor and Reviewers,

We thank the three reviewers for their careful reading and constructive comments. They led to substantive improvements of both the manuscript and the software. In summary:

- Event timing was quantified in a controlled simulation with known ground truth and four Bluetooth delivery scenarios (new Sections 2.5(iii) and 3.4, Table 5). The analysis also revealed that the dominant error was not Bluetooth latency but the time beats wait in the sensor before each notification; the software now aligns the cumulative RR timeline to the arrival of the notifications, which reduced the median beat-timing error from 552 ms to 65 ms.
- A sensitivity analysis of the artifact settings was added (new Sections 2.5(iv) and 3.5, Table 6). It showed that the former default absolute threshold of 300 ms can let premature beats through; the default is now a 20% relative rule. An automatic artifact-correction method (Lipponen and Tarvainen, 2019), verified against NeuroKit2, is now available for stored sessions.
- Data protection and security are described in a new paragraph (Section 2.2), and the software now verifies its libraries with Subresource Integrity and makes no third-party request other than for these libraries.
- Derived indices are presented consistently as descriptive or exploratory: the Stress Recovery Index is now disabled by default, its rationale is stated, its "excellent/poor" labels were replaced by neutral score bands, and the clinical recommendations were removed from the application's report.
- pNN50 now uses the Task Force denominator, and the comparison with NeuroKit2 is exact for this index.
- The ECG recorded from Polar sensors can now be stored and exported.
- The Introduction (novelty), Methods (alignment, statistics, synthetic realizations, automated tests), Results (data integrity details, independence), Discussion, and Conclusions (now with numerical results) were revised accordingly.

All new analyses are reproducible from the repository (folder `verification`: `timing_simulation.py`, `artifact_sensitivity.py`, `compare_artifacts.py`, `compare_neurokit2.py`), and the automated test suite now contains 140 checks in 31 tests, all passing. Below we reply point by point; reviewer comments are in italics, and the locations of the changes refer to the revised manuscript. A version with tracked changes is provided.

# Reviewer 1

Comment 1. Novelty and contribution of the article is described too short.

Response. We agree. The Introduction now states the novelty and the contribution explicitly in a new paragraph (end of the Introduction). The contribution is an acquisition layer rather than a new analysis method, with four parts: (1) the combination, in one installation-free application, of functions that among the tools in Table 1 are only available separately or not documented (protocol-driven event markers, participant-level organization, parallel raw and filtered streams, persistence that survives Bluetooth loss, and export); (2) placing events and heartbeats on a single clock, with a timing accuracy that is now quantified; (3) transparent and reversible preprocessing, with configurable artifact rules, a reported sensitivity analysis, and retrospective re-cleaning from the unmodified raw stream; and (4) distribution of the software with its own verification (scripts, synthetic benchmarks with known ground truth, and automated end-to-end tests).

Comment 2. How is the cybersecurity of medical and personal data addressed?

Response. Thank you for raising this point, which was only mentioned briefly. We added a paragraph "Data protection and security" (Section 2.2) and strengthened the software:

- CardioTrace has no server component: it transmits no physiological or personal data, uses no accounts, cookies, analytics, or telemetry, and data leave the device only as files exported by the user.
- Web Bluetooth is available only in secure (HTTPS) contexts, and pairing requires an explicit user action in the browser's own device dialog.
- Stored data (IndexedDB and local storage) are isolated per origin by the browser, so other websites cannot read them.
- The interface libraries are pinned to exact versions and are now verified with Subresource Integrity hashes, so a modified copy is refused by the browser. We also removed the web fonts that the report and monitor windows loaded from a third-party server, so the only network requests are for these verified libraries.
- User-entered text is escaped before display to prevent script injection.
- We state the limits explicitly: stored data are not encrypted by the application, so their protection relies on the operating system and the browser profile; participant profiles should contain pseudonymous codes; exported files must be handled under each study's data-management and ethics rules (e.g., GDPR); and exports also serve as backups because clearing the browser's site data deletes stored sessions.

Comment 3. The "Conclusions" section is too brief and lacks numerical data.

Response. The Conclusions were rewritten and now report the main numerical results of each verification level: agreement with EliteHRV (R² = 0.9999, RMSE = 0.62 ms, limits of agreement −1.26 to +1.18 ms, no missed or duplicated intervals), agreement with NeuroKit2 (within 0.05%; identical artifact detections in nine series), the LF/HF bias (1–8%), the timing result (median error reduced from 552 to 65 ms, 95th percentile 115 ms), the artifact-sensitivity result, and the test suite (140 checks), together with the remaining limitations.

# Reviewer 2

General comment on timing. A major motivation for CardioTrace is to improve the temporal alignment between physiological recordings and experimental events. However, the authors acknowledge that event timing may be limited by Bluetooth latency and jitter. I think this should be clearly discussed in relation to the intended applications.

Response. We agree and thank the reviewer for this comment, which led to the most important change of the revision. We quantified the timing in a controlled simulation (Section 2.5(iii); Section 3.4; Table 5) and discuss the result in relation to the intended applications (Discussion, second paragraph). For HRV segmented into phases and exposures lasting tens of seconds to minutes, the remaining uncertainty (at most one interval at each boundary) is negligible; for analyses locked to brief stimuli at beat resolution, a hardware-synchronized recording remains necessary, which is now stated explicitly. Details are given in our replies to comments 1 and 12.

General comment on validation. The data-integrity validation is based on a single recording from one participant using two Polar H10 devices. Although the results are reassuring, the generalizability of these findings remains limited.

Response. We agree. The revised Results (Section 3.2) and Discussion (limitations, "Evidence base") now state explicitly that the 983 paired intervals come from one participant, one recording, and two straps of the same model, that they demonstrate agreement in one demonstration but not reliability across users, devices, or conditions, and that this requires a multi-participant study. See also our reply to comment 10.

Comment 1. Could the authors better characterize the expected timing accuracy and clarify how RR intervals should be temporally aligned with event markers?

Response. Two changes address this comment.

Characterization. We simulated twenty 12-min recordings (rest, exertion, recovery) with known beat and event times, delivered as the Polar H10 does (about one notification per second carrying the beats completed since the previous one) under nominal, jittered, bursty, and lossy Bluetooth delivery, and compared the time stamps produced by the application's own functions with the truth (Section 2.5(iii), Section 3.4, Table 5). This showed that the dominant error is not the Bluetooth latency but the time a beat waits in the sensor before its notification is sent (up to about 1 s). With the time-stamping rule of the submitted version, beats were placed a median of 552 ms after their true time and 67% of the events had an interval on the wrong side of the marker.

Improvement and alignment procedure. Because the cumulative sum of the RR intervals is an exact beat clock that differs from the host clock only by an offset, the software now estimates this offset from the lower envelope of the differences between notification arrival times and cumulative RR (Section 2.3, "Beat and event time stamps"). With this alignment, applied to every stored and exported session, the median error fell to 65 ms (95th percentile 115 ms) under nominal delivery and remained below 100 ms with jitter and bursts; only 8.5–15% of the events had an interval on the wrong side, never more than one. Event markers are stamped from the host clock when the button is pressed or a protocol phase changes, so the event-to-signal alignment equals this beat-timing error. The manuscript now states how to align intervals with markers: all times share one clock (seconds from the end of calibration), and each interval is assigned to the phase in which its time stamp, the end of the interval, falls.

Comment 2. Please provide a reference supporting the use of the RMSSD/SDNN ratio as a proxy for vagal balance.

Response. We thank the reviewer for this question. We are not aware of a validation of the RMSSD/SDNN ratio as an index of vagal balance, and we therefore removed this interpretation from the manuscript and from the application. The ratio is now described as a descriptive ratio of short-term to overall variability (Section 2.3). Using the identities RMSSD ≈ √2·SD1 and SDNN² = (SD1² + SD2²)/2 given by Brennan et al. (2001), we show that it equals approximately 2/√(1 + (SD2/SD1)²), a monotonic function of the Poincaré SD1/SD2 ratio, and we state that it is not presented as a validated index of vagal or autonomic balance. In the application, the plot is now titled "RMSSD/SDNN ratio" and the "balanced" annotation and the interpretive text in the report were removed.

Comment 3. Is it possible to export the ECG traces recorded by the device itself, rather than only the derived RR intervals?

Response. In the submitted version the ECG was displayed but not stored. Prompted by this comment, the application now stores the complete ECG recorded from Polar sensors (130 Hz, microvolts) with each session and exports it as a separate CSV file on the same clock as the RR intervals and event markers (Section 2.2, persistence layer; Section 2.4, data export (vii); Table 2). The ECG clock was also modified so that bursts of queued packets can no longer produce overlapping sample times in the stored record. These functions are covered by the automated tests. The ECG is only available from Polar sensors that implement the Polar Measurement Data service.

Comment 4. Although the authors appropriately describe this stress recovery index as exploratory and unvalidated, its calculation seems to be somewhat arbitrary. Please clarify the rationale for selecting these components, weights, and thresholds.

Response. We agree that the choices are heuristic, and the revised text says so plainly (Section 2.3, "Stress Recovery Index"). The three components were chosen to summarize in one display the short-term variability (RMSSD), the spectral distribution (LF/HF), and the heart-rate response of the recording; the approximately equal weights, the RMSSD cap of 100 ms, and the LF/HF breakpoints were set by the developers to spread typical short-recording values over the 0–100 scale and were not derived from data or published norms. Consistent with this, the index is now disabled by default, its four score bands are shown without physiological labels, and the application's information panel and report no longer contain claims of validation or clinical recommendations. The index is described only for completeness of the software description.

Comment 5. Could the authors explain why EliteHRV was selected? I believe Kubios HRV can also directly receive RR intervals from devices such as the Polar H10 via Bluetooth. Is the export from EliteHRV including raw RR without filtering?

Response. EliteHRV was chosen because it is a widely used, freely available application that records RR intervals from the Polar H10 over Bluetooth Low Energy and exports them as plain text; we agree that Kubios HRV would have been an equally suitable reference, and this is now stated (Section 2.5(i)) and listed among the future comparisons (Discussion). Regarding filtering: the EliteHRV export contained the raw intervals, without artifact correction, and for CardioTrace the raw and the artifact-filtered streams of this recording are identical, because no interval was rejected; this is now stated in Section 2.5(i). Moreover, in this recording the question does not affect the comparison, because within the 983 paired intervals there was no missed or duplicated interval in either series and CardioTrace's artifact rules rejected no interval at any setting (Section 3.2), so the two raw series were compared interval by interval.

Comment 6. How was the agreement between the derived HRV features quantified in Section 2.5 (ii)? Please provide further details on the statistical approach used.

Response. Because CardioTrace and NeuroKit2 receive exactly the same intervals, this is a deterministic comparison of two implementations rather than a statistical estimate; agreement is reported for each index as the relative difference, 100 × (CardioTrace − NeuroKit2)/NeuroKit2. For the synthetic series, the error of each method with respect to the known true ratio is summarized as mean ± SD over noise seeds. This is now stated in Section 2.5(ii).

Comment 7. How many realizations of the synthetic RR series have been generated in total?

Response. Twenty series for the ratio analysis (four ratios × five noise seeds) and fifteen for the heart-rate analysis (three mean intervals × five seeds), of which the five at 850 ms coincide with the ratio-1 series; in total, 30 distinct synthetic series. This is now stated in Section 2.5(ii). The new analyses add 80 simulated 12-min recordings for timing (20 per scenario) and 60 synthetic series for the artifact sensitivity analysis (20 per condition).

Comment 8. I would recommend to start Section 2.5 (iii) with a generally understandable statement on the purpose and nature of the automated functional tests.

Response. Done (now Section 2.5(v)). The paragraph begins: "Beyond the correctness of the calculations, the application must behave correctly as a whole when a researcher uses it: connect, record, mark events, lose the link, save, and export. To check this, automated end-to-end tests operate the real application in a browser exactly as a user would, but against a simulated Polar H10 … so that error conditions can be reproduced on demand."

Comment 9. I am not entirely clear how this alignment was performed. Were timestamps used to determine how many intervals should be discarded?

Response. Time stamps were not used, because the two applications run on different clocks. The series were aligned by sequence matching: the number of leading CardioTrace intervals to discard was chosen as the offset (between 0 and 40 intervals) that minimized the root mean squared difference between the two series. The optimum was unambiguous (offset of 13 intervals, RMSE 0.62 ms, versus 18.1 ms or more for the neighboring offsets): CardioTrace had recorded 13 intervals before EliteHRV started and 6 after it stopped. The procedure is described in Section 2.5(i) and the result in Section 3.2, and the explanation was added to the data README in the repository.

Comment 10. How was the verification dataset collected and assessed? Were the recordings obtained under resting conditions, for example, in a supine position? … including data collected under more varied physiological conditions, potentially involving an intervention (e.g. one of the built-in protocols), would strengthen the validation … Additionally, this is a validation based on a single recording from one participant using two Polar H10 devices.

Response. The recording was made in a seated resting position, with the two chest straps worn at the level of the xiphoid process, one slightly below the other; this is now stated in Section 2.6.

We agree that recordings under more varied conditions, including transitions between conditions such as paced breathing or a Valsalva maneuver, and from more participants would strengthen the validation. The purpose of the two-strap recording in this software article is narrower: to show that the exported intervals depend on the device firmware rather than on the acquiring application, which is a property of the data path and does not depend on the physiological condition. We have therefore (i) stated explicitly in the Results and the Discussion that the 983 intervals demonstrate agreement in one demonstration and not reliability across users, devices, or conditions; (ii) added two analyses that cover a broader range of conditions with known ground truth, namely the timing simulation, which includes rest, exertion, and recovery phases with transitions, and the artifact sensitivity analysis, which includes paced breathing at 0.1 Hz with very large respiratory sinus arrhythmia; and (iii) listed a multi-participant study with paced breathing, orthostatic, Valsalva, and exercise protocols as future work.

Comment 11. What is the standard way of calculation [of pNN50]? Please clarify the rationale for this choice and consider harmonizing the definitions before comparison. … whether NeuroKit2 is the most appropriate toolbox for comparison … RHRV offers wavelet-based approaches for HRV analysis.

Response. The standard definition, by the Task Force of the European Society of Cardiology and the North American Society of Pacing and Electrophysiology (1996), divides the number of successive differences larger than 50 ms by the total number of NN intervals, which is the definition used by NeuroKit2. CardioTrace divided by the number of differences, a common variant without a specific rationale, so we harmonized it: CardioTrace now uses the Task Force definition, the pNN50 values are identical (Table 3), and the largest remaining difference is 0.04% in SD2, which we explain (Section 3.3).

Regarding the choice of toolbox: for the time-domain and Poincaré indices NeuroKit2 implements the standard definitions, so the comparison is meaningful. For spectral indices the reviewer is right that Welch's method and the continuous wavelet transform are different estimators and are not expected to coincide on real data. RHRV does offer wavelet-based HRV analysis, but it uses the maximal overlap discrete wavelet packet transform (García et al., 2013), a different decomposition from the Morlet continuous wavelet transform used by CardioTrace, so it would not be a closer reference, and we are not aware of a widely used HRV toolbox with a Morlet continuous wavelet transform. For this reason the spectral estimates are benchmarked against the known truth of synthetic signals (Table 4), which is independent of any second estimator. This is now explained in Section 3.3. NeuroKit2 is also the natural reference for the new automatic artifact correction, whose detections matched NeuroKit2 exactly (Section 3.3).

Comment 12. L. 446: "the timing accuracy of event markers has not been quantified." My understanding this seems crucial as one major advantage of the software is supposed to be the alignment between physiological recordings and experimental events.

Response. We agree, and the timing accuracy is now quantified (Sections 2.5(iii) and 3.4, Table 5; see our reply to comment 1). The limitation was rewritten accordingly: the timing has been quantified in simulation with assumed delivery latencies, and the remaining step, a measurement against a hardware trigger on real devices and operating systems, is stated as a limitation and as future work.

# Reviewer 3

Comment 1 (event timing). Please add a controlled test using known event times and delayed or bursty notifications, reporting typical and worst-case timing errors.

Response. Done. The controlled test uses known beat and event times and four delivery scenarios, including delayed (jittered) and bursty notifications and lost notifications, and reports typical (median) and worst-case (95th percentile and maximum) errors, together with the share of events that had an interval on the wrong side of the marker (Sections 2.5(iii) and 3.4, Table 5). The nominal scenario was also run end to end through the application's Bluetooth handler and Mark Event action. The test led to an improved time-stamping procedure (Section 2.3), which reduced the median error from 552 ms to 65 ms; with bursty delivery the median was 65 ms, the 95th percentile 127 ms, and the maximum 627 ms. The worst cases, above 1 s, occurred only in the last seconds of a recording after a lost notification, which is now reported. The relevance for brief exposures is discussed explicitly (Discussion): the remaining uncertainty is negligible for phases lasting tens of seconds or more but insufficient for responses locked to brief stimuli at beat resolution.

Comment 2 (statistical independence). 983 intervals from one person and two similar chest straps are not 983 independent validations. … Please make this distinction explicit and report any missed, duplicated or discarded intervals.

Response. We agree. Section 3.2 now states that the 983 pairs come from one participant, one recording, and two straps of the same model, so they establish agreement in one demonstration and not reliability across users or recording conditions; the same is stated in the limitations. We also report that 19 intervals were discarded (13 recorded by CardioTrace before EliteHRV started and 6 after it stopped), that no interval was missed or duplicated by either application within the paired segment (no interval exceeded 1.6 times the median and no pair differed by more than 7.3 ms), and that CardioTrace's artifact rules rejected no interval. We further explain the residual differences: the Polar H10 transmits intervals in units of 1/1024 s, which CardioTrace stores unchanged, whereas EliteHRV exports whole milliseconds; after rounding, 72.9% of the pairs were identical.

Comment 3 (sensitivity to artifact rules). A short sensitivity analysis comparing the 150, 300 and 500 ms settings, including the proportion of intervals rejected and their effect on RMSSD and SDNN.

Response. Done (Sections 2.5(iv) and 3.5, Table 6). In addition to the three absolute thresholds we included a 20% relative rule, a running-median rule, and the automatic method. On the real recording no interval was rejected by any live rule. On synthetic resting series with 1% and 3% artifacts, the 300 ms threshold let premature beats pass and overestimated RMSSD by 36% and 68% on average, and the 500 ms threshold performed worse, whereas the 150 ms threshold and the 20% relative rule kept the RMSSD error at 0.8% and 3.3% and the SDNN error within 1%. With very large respiratory sinus arrhythmia and no artifacts, the 150 ms threshold rejected 3.1% of genuine intervals, which confirms the reviewer's concern about removing genuine changes, while the 20% rule rejected none. Because the relative rule was the only one that removed the artifacts without rejecting genuine variability, it is now the default; the rule used is stored with every session and written to the exports, and stored sessions can be re-cleaned from the raw stream.

Comment 4 (interpretation of derived indices). Please retain their exploratory status clearly throughout, particularly the "excellent/poor" classifications, and avoid implying established autonomic or clinical meaning.

Response. We revised the manuscript and the software accordingly. The "excellent/good/fair/poor" labels were replaced by neutral score bands (0–34, 35–54, 55–74, 75–100) in the manuscript and the application; the SRI is now disabled by default and labelled exploratory wherever it appears; its information panel no longer claims validation; and the application's report no longer contains uncited reference ranges, clinical notes, "recovery" categories, or recommendations. In the manuscript, LF/HF, the RMSSD/SDNN ratio (no longer called a vagal proxy; see Reviewer 2, comment 2), and the SRI are presented as descriptive or exploratory displays without autonomic or clinical meaning (Sections 2.3 and 2.4, Discussion, and Conclusions), and the positive LF/HF bias is reported in the Results and in the Discussion.

# Other changes

- Funding: the statement was aligned with the submitted version.
- Software description updated to the revised version: support and warnings for other Bluetooth heart-rate sensors, import of RR files (including Garmin FIT files with beat-to-beat data), storage of the device, calibration, and artifact rule with each session, and approximately 7,700 lines of code.
- Software versions used for the verification updated (Section 2.7), and the generative-AI statement and acknowledgments updated to the revision.
- New references: Lipponen and Tarvainen (2019), Peltola (2012), and García et al. (2013).

We hope that the revised manuscript is now suitable for publication in Technologies.
