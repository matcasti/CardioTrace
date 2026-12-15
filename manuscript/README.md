# Published article

`technologies-14-00864.pdf` is the article as published by the journal (received 27 October 2026, accepted
10 December 2026, published 12 December 2026):

> Castillo-Aguilar, M.; Mabe-Castro, D.; Viscor, G.; Núñez-Espinosa, C. CardioTrace: An Open-Source Browser-Based
> Platform for Real-Time RR Interval Acquisition and Event Annotation in Public Health and Environmental Heart Rate
> Variability Research. *Technologies* **2026**, *14*, 864. https://doi.org/10.3390/technologies14120864

## Which version of CardioTrace the article describes

The article describes the application **as of commit `4b46b80` (2026-12-08, second round of revisions)**. The
application code did not change until the proof was approved (commit `68017c0`, 2026-12-11), so both commits contain
exactly the version in the article: IndexedDB schema version 6, the full Plotly.js 2.27.0 bundle, and the automated
tests reported in the article (31 browser tests, 140 checks).

To get that version:

```bash
git checkout 4b46b80
```

Later versions of the repository add features and fixes that the article does not describe; they are listed in the
main [README](../README.md) (for example the "How to cite" message and the second review of 2026-12-14, the
performance round of 2026-12-15 — ECG in its own database store, schema version 7, the Plotly cartesian bundle and
JSZip loaded on demand — and the interface refresh of the same day). The numerical HRV results do not change between
these versions.

## Contents of this folder

| Path | What it is |
|---|---|
| `technologies-14-00864.pdf` | The published article (MDPI *Technologies*, open access, CC BY 4.0) |
| `raw_data/` | The two-strap recording analysed in the article (CardioTrace and Elite HRV exports, preparation script): Supplementary Folder S3 of the article; also used by `verification/` |

## Supplementary materials named in the article

| In the article | Where it is |
|---|---|
| Folder S1: verification | [`../verification/`](../verification/) |
| Folder S2: tests | [`../tests/`](../tests/) (the version in the article: commit `4b46b80`) |
| Folder S3: manuscript/raw_data | [`raw_data/`](raw_data/) |
| File S1: graphical abstract | [`manuscript/graphical-abstract.png` at commit `68017c0`](https://github.com/matcasti/CardioTrace/blob/68017c0/manuscript/graphical-abstract.png) |

The manuscript sources (Quarto and Word files, figures, references, the graphical abstract) and the peer-review
documents that used to be in this folder remain in the repository history, for example at commit `68017c0`
([browse it on GitHub](https://github.com/matcasti/CardioTrace/tree/68017c0/manuscript)):

```bash
git ls-tree -r --name-only 68017c0 manuscript   # what the folder held
git checkout 68017c0 -- manuscript    # restore it in your working copy
```
