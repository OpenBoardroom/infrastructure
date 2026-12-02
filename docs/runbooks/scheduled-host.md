# What a scheduled host needs

A home server or a cloud cron job can take over from the laptop by following this. It isn't built.

- **Software:** Docker, or Python 3.13 with uv; `dbmate` only for migrations, run by a person.
- **Secrets:** `OBR_DATABASE_URL` (`pipeline_rw`), `OBR_EDGAR_USER_AGENT` (the organization's contact), and `ANTHROPIC_API_KEY` only if paid stages are scheduled. Keep them in the host's secret store, never in a file in a repository.
- **Storage:** the filing cache, about 0.4 GB a season, on persistent disk. Losing it costs a re-download from EDGAR, not data.
- **Schedule:** discover and fetch nightly; publish and the quality check after them. These are free.
- **Paid stages stay manual,** or run under a monthly cap that stops and notifies when reached, until a later decision says otherwise. Each scheduled run reports what is waiting.
- **No inbound ports.** The host only makes outbound connections (EDGAR, Claude, the database, R2).
- **Backups:** if the host also takes over backups, take the table counts inside the same snapshot as the dump (`pg_dump --snapshot`, or counts from a `repeatable read` transaction), since the pipeline may be writing.
