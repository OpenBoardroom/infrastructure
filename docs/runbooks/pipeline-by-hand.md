# Run the pipeline by hand

Until a scheduled host exists, Quinn runs `obr` from the laptop against production as `pipeline_rw` (`OBR_DATABASE_URL`). The filing cache stays on the laptop. Every paid stage waits for Quinn's go-ahead; batch it when the work can wait a day (half price).

## A season, in order

| Stage | Command | Paid? | Recent cost (`architecture/docs/planning/05-cost-tracking.md`) |
|---|---|---|---|
| Discover | `obr discover --since … --until …` | No (EDGAR, ≤ 8 requests a second) | — |
| Fetch | `obr fetch` | No | — |
| Extract | `obr extract --submit`, then `--collect` | **Yes** | about $0.30 a proxy batched; $31.56 for the 2026 season's batch |
| Review | `obr review …` (Quinn) | No | — |
| Publish | `obr publish` | No | — |
| Supplements | `obr supplements --submit`, then `--collect` | **Yes** | $2.01 for 2026 |
| Reconcile | `obr reconcile --submit`, then `--collect` | **Yes** | $3.97 for 2026 |
| Procedures | `obr procedures --submit`, then `--collect` | **Yes** | $4.45 for 2026; about $3.50 a season at prompt v2 **(estimate)** |
| Quality check | `obr quality check --season YYYY`, then `quality review` (Quinn) | No | — |

Run discovery before the quality check, so each frequency meeting's 10-Q and 10-K search is recorded. Log every paid run in the cost log.
