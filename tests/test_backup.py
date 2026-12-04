"""Tests for the backup helpers and workflows (BR-47)."""

import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer

from infra.backup import compare_counts, dump_key, table_counts

ROOT = Path(__file__).resolve().parents[1]


def test_dump_key() -> None:
    assert dump_key(date(2026, 12, 2)) == "daily/2026-12-02.dump"
    assert dump_key(date(2026, 12, 2), "counts.json") == "daily/2026-12-02.counts.json"


def test_compare_counts_names_differences() -> None:
    assert compare_counts({"a": 3, "b": 1}, {"a": 3, "b": 2}) == ["b: expected 1, restored 2"]
    assert compare_counts({"a": 3, "c": 4}, {"a": 3}) == ["c: expected 4, restored missing"]
    assert compare_counts({"a": 3}, {"a": 3, "z": 1}) == ["z: expected missing, restored 1"]
    assert compare_counts({"a": 3}, {"a": 3}) == []


@pytest.fixture()
def pg() -> Iterator[PostgresContainer]:
    with PostgresContainer("postgres:17", dbname="source", driver=None) as container:
        yield container


def url(pg: PostgresContainer, dbname: str) -> str:
    return (
        f"postgresql://{pg.username}:{pg.password}@{pg.get_container_host_ip()}:"
        f"{pg.get_exposed_port(5432)}/{dbname}"
    )


def test_round_trip(pg: PostgresContainer) -> None:
    with psycopg.connect(url(pg, "source"), autocommit=True) as conn:
        conn.execute("create table companies (id int); insert into companies values (1), (2)")
        conn.execute("create table reviews (id int); insert into reviews values (1)")
        conn.execute("create database restored")
        expected = table_counts(conn)
    assert expected == {"companies": 2, "reviews": 1}
    for command in (
        f"pg_dump -Fc -U {pg.username} -d source -f /tmp/b.dump",
        f"pg_restore --no-owner --no-privileges -U {pg.username} -d restored /tmp/b.dump",
    ):
        code, output = pg.exec(["sh", "-c", command])
        assert code == 0, output
    with psycopg.connect(url(pg, "restored")) as conn:
        assert compare_counts(expected, table_counts(conn)) == []


def test_backup_leaves_out_host_extensions(pg: PostgresContainer) -> None:
    # First restore test (2026-12-03): the dump carried Crunchy Bridge's pgaudit,
    # which stock postgres:17 lacks. Our schema uses no extensions, so the backup
    # carries none and restores on any host. pg_trgm stands in for the host's.
    workflow = (ROOT / ".github" / "workflows" / "backup.yml").read_text()
    match = re.search(r'pg_dump (-Fc.*?)"\$DATABASE_URL"', workflow)
    assert match, "backup.yml's pg_dump command not found"
    with psycopg.connect(url(pg, "source"), autocommit=True) as conn:
        conn.execute("create extension pg_trgm; create table companies (id int)")
    code, output = pg.exec(
        ["sh", "-c", f"pg_dump {match[1]}-U {pg.username} -d source -f /tmp/h.dump"]
    )
    assert code == 0, output
    code, output = pg.exec(["pg_restore", "-l", "/tmp/h.dump"])
    assert code == 0, output
    assert isinstance(output, bytes)
    toc = output.decode()
    assert "TABLE public companies" in toc
    assert " EXTENSION " not in toc


def test_backup_workflow_fails_on_empty_upload() -> None:
    workflow = (ROOT / ".github" / "workflows" / "backup.yml").read_text()
    assert "s3api head-object" in workflow
    assert "ContentLength" in workflow


def test_restore_test_fails_on_count_differences() -> None:
    workflow = (ROOT / ".github" / "workflows" / "restore-test.yml").read_text()
    assert "python -m infra.backup compare" in workflow
    assert "postgres:17" in workflow


def test_compare_counts_refuses_an_empty_backup() -> None:
    # Final review: a dump of the wrong database has no tables and must not pass.
    assert compare_counts({}, {}) == ["no tables in the backup's counts"]


def test_backup_masks_the_database_host() -> None:
    # Final review: connection errors print the host; this repo's logs are public.
    workflow = (ROOT / ".github" / "workflows" / "backup.yml").read_text()
    assert "::add-mask::" in workflow
    assert workflow.index("::add-mask::") < workflow.index("pg_dump -Fc")


def test_pulumi_never_creates_the_stack_in_ci() -> None:
    # Final review: the stack (and its encryption salt) is created once by hand.
    workflow = (ROOT / ".github" / "workflows" / "pulumi.yml").read_text()
    assert "--create" not in workflow
    assert '${{ secrets.R2_ACCOUNT_ID }}"' not in workflow.split("run: |", 1)[1]
