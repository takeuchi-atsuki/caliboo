-- 専用DBの所有ロールで初回の移行後に実行する。caliboo_runtime は事前作成した NOLOGIN ロール。
\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
    IF current_database() IN ('postgres', 'template0', 'template1', 'caliboo', 'caliboo_test')
       OR NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = current_database()
                      AND datdba = current_user::regrole::oid)
       OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'caliboo_runtime'
                      AND NOT rolcanlogin AND NOT rolsuper)
       OR to_regclass('public.alembic_version') IS NULL THEN
        RAISE EXCEPTION 'Use the migrated, dedicated team database as its owner';
    END IF;
END $$;

SELECT current_database() AS dbname \gset
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"dbname" TO caliboo_runtime;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO caliboo_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO caliboo_runtime;
REVOKE INSERT, UPDATE, DELETE ON public.alembic_version FROM caliboo_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO caliboo_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO caliboo_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO caliboo_runtime;
COMMIT;
