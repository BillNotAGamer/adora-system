-- ADORA V2.1-05 — Supabase PostgreSQL Security Hardening & Least-Privilege Runtime Role
-- Purpose:
--   1. Revoke unintended PUBLIC / anon / authenticated access on public.alembic_version
--      (remediating the live read-only preflight finding) and schema adora.
--   2. Create a restricted application runtime role (`adora_app_runtime`) cleanly
--      separated from migration/admin credentials.
--   3. Keep PostGIS accessible in schema `extensions` without altering Supabase system schemas.
--
-- Execution policy:
--   - Execute ONLY after owner approval and verified backup/restore.
--   - Never hardcode passwords in SQL or commit credentials to Git.
--   - Set the runtime role password separately via an operator secret injection command:
--       ALTER ROLE adora_app_runtime WITH LOGIN PASSWORD '<owner-generated-strong-secret>';

BEGIN;

-- 1. Lock down Alembic revision metadata in schema `public` from PostgREST API roles.
DO $$
BEGIN
    IF to_regclass('public.alembic_version') IS NOT NULL THEN
        EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC';
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
            EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM anon';
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM authenticated';
        END IF;
    END IF;
END
$$;

-- 2. Ensure schema `adora` remains completely isolated from Supabase Data API roles.
REVOKE ALL ON SCHEMA adora FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        EXECUTE 'REVOKE ALL ON SCHEMA adora FROM anon';
        EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA adora FROM anon';
        EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA adora FROM anon';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        EXECUTE 'REVOKE ALL ON SCHEMA adora FROM authenticated';
        EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA adora FROM authenticated';
        EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA adora FROM authenticated';
    END IF;
END
$$;

-- 3. Provision least-privilege application runtime role (no DDL, no superuser, no bypass RLS).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adora_app_runtime') THEN
        CREATE ROLE adora_app_runtime
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOBYPASSRLS;
    END IF;
END
$$;

-- 4. Grant strictly bounded runtime privileges.
GRANT USAGE ON SCHEMA adora TO adora_app_runtime;
DO $$
BEGIN
    IF to_regnamespace('extensions') IS NOT NULL THEN
        EXECUTE 'GRANT USAGE ON SCHEMA extensions TO adora_app_runtime';
    END IF;
END
$$;

-- Runtime role may read/write rows in `adora` tables and use sequences, but NEVER run DDL.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA adora TO adora_app_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA adora TO adora_app_runtime;
REVOKE CREATE ON SCHEMA adora FROM adora_app_runtime;
REVOKE CREATE ON SCHEMA public FROM adora_app_runtime;

-- Allow read-only schema-version inspection so `/api/v1/ready` verifies `0011_survey_discovery_ai`
-- without granting any write or DDL capability on `public.alembic_version`.
DO $$
BEGIN
    IF to_regclass('public.alembic_version') IS NOT NULL THEN
        EXECUTE 'GRANT USAGE ON SCHEMA public TO adora_app_runtime';
        EXECUTE 'REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.alembic_version FROM adora_app_runtime';
        EXECUTE 'GRANT SELECT ON TABLE public.alembic_version TO adora_app_runtime';
    END IF;
END
$$;

-- Set default search_path for the runtime role so PostGIS geography/geometry resolve cleanly
-- over Supabase Session Pooler without requiring libpq startup options.
ALTER ROLE adora_app_runtime SET search_path = pg_catalog, public, extensions;

-- Ensure future migration tables/sequences in schema `adora` inherit least-privilege grants.
ALTER DEFAULT PRIVILEGES IN SCHEMA adora
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO adora_app_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA adora
    GRANT USAGE, SELECT ON SEQUENCES TO adora_app_runtime;

COMMIT;
