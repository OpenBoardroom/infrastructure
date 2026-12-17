"""Tests for db/roles.sql: the five roles, created portably on any Postgres 17 (BR-47)."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("obr_owner", "pipeline_rw", "web_ro", "web_report", "backup_ro")
DB = "openboardroom"


@pytest.fixture()
def pg() -> Iterator[PostgresContainer]:
    container = PostgresContainer("postgres:17", dbname=DB, driver=None).with_volume_mapping(
        str(ROOT / "db"), "/roles", "ro"
    )
    with container:
        yield container


def run_roles(pg: PostgresContainer, passwords: dict[str, str]) -> tuple[int | None, str]:
    """Run roles.sql as the container's admin, passing each value as a psql variable."""
    args = ["psql", "-U", pg.username, "-d", DB, "-v", "ON_ERROR_STOP=1", "-v", f"db={DB}"]
    for role in ROLES:
        args += ["-v", f"{role}_password={passwords[role]}"]
    code, output = pg.exec([*args, "-f", "/roles/roles.sql"])
    return code, output.decode() if isinstance(output, bytes) else str(output)


def login(pg: PostgresContainer, role: str, password: str) -> psycopg.Connection:
    return psycopg.connect(
        host=pg.get_container_host_ip(), port=int(pg.get_exposed_port(5432)), dbname=DB,
        user=role, password=password,
    )  # fmt: skip


def admin(pg: PostgresContainer) -> psycopg.Connection:
    return login(pg, pg.username, pg.password)


PASSWORDS = {role: f"{role}-first" for role in ROLES}


def test_creates_the_five_roles(pg: PostgresContainer) -> None:
    code, output = run_roles(pg, PASSWORDS)
    assert code == 0, output
    with admin(pg) as conn:
        rows = conn.execute(
            "select rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole from pg_roles "
            "where rolname = any(%s) order by rolname",
            (list(ROLES),),
        ).fetchall()
    assert [r[0] for r in rows] == sorted(ROLES)
    assert all(r[1:] == (True, False, False, False) for r in rows)


def test_owner_owns_database_and_schema(pg: PostgresContainer) -> None:
    assert run_roles(pg, PASSWORDS)[0] == 0
    with admin(pg) as conn:
        owners = conn.execute(
            "select (select pg_get_userbyid(datdba) from pg_database where datname = %s), "
            "(select pg_get_userbyid(nspowner) from pg_namespace where nspname = 'public')",
            (DB,),
        ).fetchone()
    assert owners == ("obr_owner", "obr_owner")


def test_rerun_is_idempotent_and_rotates_passwords(pg: PostgresContainer) -> None:
    assert run_roles(pg, PASSWORDS)[0] == 0
    second = {role: f"{role}-second" for role in ROLES}
    code, output = run_roles(pg, second)
    assert code == 0, output
    for role in ROLES:
        with login(pg, role, second[role]) as conn:
            assert conn.execute("select current_user").fetchone() == (role,)
    with pytest.raises(psycopg.OperationalError):
        login(pg, "web_ro", PASSWORDS["web_ro"])
    with pytest.raises(psycopg.OperationalError):
        login(pg, "web_report", PASSWORDS["web_report"])


@pytest.mark.parametrize("role", ROLES)
def test_empty_password_stops_before_changing_any_role(pg: PostgresContainer, role: str) -> None:
    # Postgres clears a password set to '' ("no password assigned"), which locked
    # Hyperdrive out of web_ro when an unset shell variable reached -v (2026-12-17).
    assert run_roles(pg, PASSWORDS)[0] == 0
    code, output = run_roles(pg, {**PASSWORDS, role: ""})
    assert code != 0
    assert f"{role}_password is empty" in output
    for each in ROLES:
        with login(pg, each, PASSWORDS[each]) as conn:
            assert conn.execute("select current_user").fetchone() == (each,)


def test_password_with_quotes_is_safe(pg: PostgresContainer) -> None:
    value = 'it\'s a "test" \\ value; drop role pipeline_rw;--'
    tricky = {**PASSWORDS, "web_ro": value, "web_report": value}
    code, output = run_roles(pg, tricky)
    assert code == 0, output
    for role in ("web_ro", "web_report"):
        with login(pg, role, tricky[role]) as conn:
            assert conn.execute("select current_user").fetchone() == (role,)
    with admin(pg) as conn:
        assert conn.execute(
            "select count(*) from pg_roles where rolname = 'pipeline_rw'"
        ).fetchone() == (1,)


def test_public_cannot_create_in_schema(pg: PostgresContainer) -> None:
    assert run_roles(pg, PASSWORDS)[0] == 0
    with (
        login(pg, "web_ro", PASSWORDS["web_ro"]) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("create table intruder (id int)")


def test_web_report_has_no_privileges(pg: PostgresContainer) -> None:
    assert run_roles(pg, PASSWORDS)[0] == 0
    with login(pg, "web_report", PASSWORDS["web_report"]) as conn:
        assert conn.execute("select 1 from pg_tables limit 1").fetchone() == (1,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("create table x ()")
