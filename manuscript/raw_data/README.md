# Data for Figure 3 and Table 3

Anonymized RR-interval series from a single adult volunteer wearing two Polar H10 chest straps at the same time, one paired to EliteHRV and one to CardioTrace.

| File | Content |
|---|---|
| `cardiotrace.txt` | RR intervals in ms exported by CardioTrace (one value per line, 3 decimals, 1/1024 s resolution). The first 13 lines were recorded before the EliteHRV recording started and the last 6 after it ended, so they are discarded for the comparison; lines 14–996 are the 983 paired intervals. The offset of 13 was found by sequence matching (it minimizes the RMSE between the two series: 0.62 ms, versus ≥ 18 ms for the neighbouring offsets); time stamps were not used because the two applications run on different clocks. |
| `elitehrv.txt` | RR intervals in ms exported by EliteHRV (integer milliseconds, one value per line, CRLF line endings), 983 values. |
| `prep-data.R` | Aligns the two series, computes R², RMSE, MAPE, bias and 95 % limits of agreement, and writes `../figure-3.png`. |

Recording duration 10.4 min, mean RR 634.5 ms. No identifying information is included.

**License of the data:** [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/),
the same license as the article that analyses them ([`../technologies-14-00864.pdf`](../technologies-14-00864.pdf)). You may share and adapt the data
for any purpose, provided you cite the article (see [How to cite](../../README.md#how-to-cite)).
The code in this repository, including `prep-data.R`, is released under the [MIT License](../../LICENSE.md).
