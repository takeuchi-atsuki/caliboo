-- Dockerの初回初期化専用。アプリとテストには別のDB・非特権ロールを割り当てる。
\getenv local_password POSTGRES_PASSWORD
CREATE ROLE caliboo LOGIN PASSWORD :'local_password';
CREATE ROLE caliboo_test LOGIN PASSWORD :'local_password';
\unset local_password
ALTER ROLE postgres PASSWORD NULL;

CREATE DATABASE caliboo OWNER caliboo;
CREATE DATABASE caliboo_test OWNER caliboo_test;
REVOKE CONNECT ON DATABASE caliboo FROM PUBLIC;
REVOKE CONNECT ON DATABASE caliboo_test FROM PUBLIC;
GRANT CONNECT ON DATABASE caliboo TO caliboo;
GRANT CONNECT ON DATABASE caliboo_test TO caliboo_test;
