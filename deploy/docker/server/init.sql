-- 共有インスタンスの初回だけ実行する。パスワードの設定前は誰も TCP でログインできない。
\set ON_ERROR_STOP on
ALTER ROLE postgres PASSWORD NULL;
CREATE ROLE caliboo_migrator NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE caliboo_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE DATABASE caliboo_shared OWNER caliboo_migrator;
REVOKE ALL ON DATABASE caliboo_shared FROM PUBLIC;
GRANT CONNECT ON DATABASE caliboo_shared TO caliboo_migrator;

\connect caliboo_shared
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE ROLE developer_1 NOLOGIN IN ROLE caliboo_runtime;
CREATE ROLE developer_2 NOLOGIN IN ROLE caliboo_runtime;
CREATE ROLE developer_3 NOLOGIN IN ROLE caliboo_runtime;
CREATE ROLE developer_4 NOLOGIN IN ROLE caliboo_runtime;
CREATE ROLE developer_5 NOLOGIN IN ROLE caliboo_runtime;
COMMIT;
