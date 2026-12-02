"""Backup helpers for the nightly dump and the monthly restore test (BR-47).

The workflows call this module's CLI:

    python -m infra.backup counts DATABASE_URL OUT.json
    python -m infra.backup compare EXPECTED.json DATABASE_URL

``counts`` records every table's exact row count beside a dump; ``compare``
checks a restored database against them and exits non-zero, naming each table
that differs.
"""

import json
import sys
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql


def dump_key(day: date, suffix: str = "dump") -> str:
    """The R2 object key for a day's backup file."""
    return f"daily/{day.isoformat()}.{suffix}"


def table_counts(conn: psycopg.Connection) -> dict[str, int]:
    """Exact row counts for every table in schema ``public``."""
    tables = [
        t
        for (t,) in conn.execute(
            "select tablename from pg_tables where schemaname = 'public' order by tablename"
        ).fetchall()
    ]
    counts: dict[str, int] = {}
    for table in tables:
        row = conn.execute(
            sql.SQL("select count(*) from {}").format(sql.Identifier("public", table))
        ).fetchone()
        assert row is not None
        counts[table] = row[0]
    return counts


def compare_counts(expected: dict[str, int], actual: dict[str, int]) -> list[str]:
    """One message per table whose count differs or that one side lacks, sorted by table.

    A backup with no tables (the wrong database, an empty dump) never passes.
    """
    if not expected:
        return ["no tables in the backup's counts"]
    problems: list[str] = []
    for table in sorted(expected.keys() | actual.keys()):
        want, got = expected.get(table), actual.get(table)
        if want != got:
            shown_want = "missing" if want is None else want
            shown_got = "missing" if got is None else got
            problems.append(f"{table}: expected {shown_want}, restored {shown_got}")
    return problems


def main(argv: list[str]) -> int:
    """Run ``counts`` or ``compare``; see the module docstring."""
    if len(argv) == 3 and argv[0] == "counts":
        with psycopg.connect(argv[1]) as conn:
            Path(argv[2]).write_text(json.dumps(table_counts(conn), indent=2, sort_keys=True))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        expected = json.loads(Path(argv[1]).read_text())
        with psycopg.connect(argv[2]) as conn:
            problems = compare_counts(expected, table_counts(conn))
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
