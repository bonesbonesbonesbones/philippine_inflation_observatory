# PSA and BSP data snapshot

Retrieved on 8 December 2026 for the Philippine Inflation Observatory academic prototype.

| Indicator | Source | Coverage endpoint |
| --- | --- | --- |
| National all-items year-on-year inflation, 2018-based | Philippine Statistics Authority (PSA) | November 2026 |
| Monthly average Philippine peso per US dollar | Bangko Sentral ng Pilipinas (BSP) | November 2026 |
| Broad money (M3), million PHP | BSP | September 2026 |
| Policy interest rate | BSP monetary policy decisions; last decision carried forward | November 2026 |

Official sources:

- [PSA national inflation table, 0012M4ACP23](https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2M__PI__CPI__2018NEW/0012M4ACP23.px/)
- [BSP monthly exchange-rate workbook](https://www.bsp.gov.ph/statistics/external/pesodollar.xlsx)
- [BSP depository corporations survey, M3 levels](https://www.bsp.gov.ph/Statistics/Financial%20System%20Accounts/dcs_srf.xlsx)
- [BSP monetary policy decisions](https://www.bsp.gov.ph/SitePages/PriceStability/MonetaryPolicyDecision.aspx)

`source_files/` retains downloaded public workbooks and JSON responses. `sources.json` records retrieval time, exact endpoints and download hashes. `monthly_source_observations.csv` contains the validated monthly observations used by notebook 06, combined with the supplied earlier source history under `data/raw/`. `source_changes.csv` documents additions and revisions against the earlier July snapshot. `original_evaluation.csv` retains notebook 04's historical scores; these are not new accuracy measurements.

Derived data preparation is performed by this project. Money supply growth is calculated from levels; policy decisions are assigned to Philippine calendar months and carried forward between recorded decisions. October and November money supply remains unavailable. Values can be revised by the agencies. Policy effective dates and historical release dates remain limitations.

Credit PSA and BSP when reusing these data. Public availability does not itself establish unrestricted reuse, and this repository does not grant a separate license over agency data or source materials. Consult the applicable source terms for your intended use. The PSA table metadata identifies PSA as its source and marks Copyright: No. This note does not apply that metadata to other agency materials or claim agency endorsement. Forecasts and interpretations are this project's academic research outputs, not official PSA/BSP forecasts.
