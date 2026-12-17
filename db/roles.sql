-- Create OpenBoardroom's database roles on any Postgres 17 host (BR-47; ADR-0005).
--
-- Run as the host's admin role, once per host and again to rotate passwords:
--
--   psql "$ADMIN_URL" -v ON_ERROR_STOP=1 -v db=openboardroom \
--     -v obr_owner_password=... -v pipeline_rw_password=... \
--     -v web_ro_password=... -v web_report_password=... \
--     -v backup_ro_password=... -f db/roles.sql
--
-- Values are passed as psql variables and quoted with :'name', so a password
-- can hold any character. Roles are created with Postgres's defaults (no
-- superuser, createdb or createrole); later runs only set login and password,
-- because a non-superuser admin (as on managed hosts) may not touch the
-- superuser attribute at all. The backend's migrations grant on its tables;
-- this script creates no grants of its own beyond ownership.

\set ON_ERROR_STOP on

-- Check every password before changing any role. Postgres clears a password set
-- to '' ("has no password assigned"), so an unset shell variable passed as
-- -v web_ro_password="$X" would lock Hyperdrive out of the database (2026-12-17).
-- An unset psql variable fails here too, as a syntax error.
select :'obr_owner_password' = '' as empty_obr_owner,
       :'pipeline_rw_password' = '' as empty_pipeline_rw,
       :'web_ro_password' = '' as empty_web_ro,
       :'web_report_password' = '' as empty_web_report,
       :'backup_ro_password' = '' as empty_backup_ro \gset
\if :empty_obr_owner
do $$ begin raise exception 'obr_owner_password is empty; no role was changed'; end $$;
\endif
\if :empty_pipeline_rw
do $$ begin raise exception 'pipeline_rw_password is empty; no role was changed'; end $$;
\endif
\if :empty_web_ro
do $$ begin raise exception 'web_ro_password is empty; no role was changed'; end $$;
\endif
\if :empty_web_report
do $$ begin raise exception 'web_report_password is empty; no role was changed'; end $$;
\endif
\if :empty_backup_ro
do $$ begin raise exception 'backup_ro_password is empty; no role was changed'; end $$;
\endif

select not exists (select 1 from pg_roles where rolname = 'obr_owner') as create_obr_owner \gset
\if :create_obr_owner
create role obr_owner login;
\endif
alter role obr_owner with login password :'obr_owner_password';

select not exists (select 1 from pg_roles where rolname = 'pipeline_rw') as create_pipeline_rw \gset
\if :create_pipeline_rw
create role pipeline_rw login;
\endif
alter role pipeline_rw with login password :'pipeline_rw_password';

select not exists (select 1 from pg_roles where rolname = 'web_ro') as create_web_ro \gset
\if :create_web_ro
create role web_ro login;
\endif
alter role web_ro with login password :'web_ro_password';

select not exists (select 1 from pg_roles where rolname = 'web_report') as create_web_report \gset
\if :create_web_report
create role web_report login;
\endif
alter role web_report with login password :'web_report_password';

select not exists (select 1 from pg_roles where rolname = 'backup_ro') as create_backup_ro \gset
\if :create_backup_ro
create role backup_ro login;
\endif
alter role backup_ro with login password :'backup_ro_password';

-- The owner runs the migrations, so it owns the database and the schema.
alter database :"db" owner to obr_owner;
alter schema public owner to obr_owner;
-- Only the owner creates objects; the migrations grant everything else.
revoke create on schema public from public;
