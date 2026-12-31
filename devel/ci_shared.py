"""一時証明書とPostgreSQLで、共有DBのTLSとDDL/DML権限分離を検証する（Linux CI）。"""

import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "deploy/docker"

ROLES = r"""
\getenv ddl_password TEST_DDL_PASSWORD
\getenv app_password TEST_APP_PASSWORD
CREATE ROLE caliboo_migrator LOGIN PASSWORD :'ddl_password';
CREATE ROLE caliboo_runtime NOLOGIN;
CREATE ROLE developer LOGIN PASSWORD :'app_password' IN ROLE caliboo_runtime;
CREATE DATABASE caliboo_shared OWNER caliboo_migrator;
"""

CHECK = """
from sqlalchemy import text
from caliboo_api import db
from caliboo_api.config import get_settings
db.init_engine(get_settings().database_url)
try:
    db.bootstrap_db()
    with db.session_scope() as session:
        assert session.scalar(text('SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()'))
        assert session.scalar(text('SELECT count(*) FROM users')) == 0
        assert session.scalar(text('SELECT count(*) FROM departments')) > 0
        assert not session.scalar(text("SELECT has_schema_privilege('public', 'CREATE')"))
        assert not session.scalar(text("SELECT has_table_privilege('alembic_version', 'UPDATE')"))
        assert session.scalar(text("SELECT has_table_privilege('reports', 'INSERT')"))
finally:
    db.dispose_engine()
"""


def run(directory: Path) -> None:
    project = "caliboo-tls-" + secrets.token_hex(10)
    env = dict(os.environ, CALIBOO_TEST_TLS_DIR=str(directory),
               CALIBOO_TEST_SETUP_PASSWORD=secrets.token_hex(32),
               TEST_DDL_PASSWORD=secrets.token_hex(32), TEST_APP_PASSWORD=secrets.token_hex(32))
    env.pop("CALIBOO_DATABASE_URL", None)
    base = ["docker", "compose", "-p", project, "--env-file", str(CONFIG / "compose-vars"),
            "-f", str(CONFIG / "compose.shared.yaml"), "-f", str(CONFIG / "compose.tls-test.yaml")]

    def compose(*args: str, stdin: str | None = None, succeeds: bool = True) -> None:
        result = subprocess.run([*base, *args], input=stdin, text=True, check=succeeds,
                                capture_output=not succeeds, env=env)
        if not succeeds:
            if result.returncode != 1 or "OperationalError" not in result.stderr:
                raise RuntimeError("信頼されていない証明書による接続拒否を確認できません")
            print("Untrusted TLS certificate rejected")

    def url(role: str, password: str) -> str:
        return (f"postgresql://{role}:{password}@database:5432/caliboo_shared"
                "?sslmode=verify-full&sslrootcert=/run/test-root.crt")

    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=database", "-addext", "subjectAltName=DNS:database",
         "-keyout", "server.key", "-out", "server.crt"],
        cwd=directory, check=True, stderr=subprocess.DEVNULL,
    )
    try:
        compose("build", "--quiet", "backend")
        compose("up", "-d", "--wait", "--wait-timeout", "120", "database")
        compose("exec", "-T", "-e", "TEST_DDL_PASSWORD", "-e", "TEST_APP_PASSWORD",
                "database", "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", stdin=ROLES)
        ddl = url("caliboo_migrator", env["TEST_DDL_PASSWORD"])
        migrate = ["run", "--rm", "--no-deps", "backend", "python", "-m", "caliboo_api.migrate"]
        env["CALIBOO_DATABASE_URL"] = ddl.replace("/run/test-root.crt", "system")
        compose(*migrate, "upgrade", "--shared", succeeds=False)
        env["CALIBOO_DATABASE_URL"] = ddl
        compose(*migrate, "upgrade", "--shared")
        compose("exec", "-T", "database", "psql", "-U", "caliboo_migrator",
                "-d", "caliboo_shared", stdin=(CONFIG / "shared-access.sql").read_text("utf-8"))
        env["CALIBOO_DATABASE_URL"] = url("developer", env["TEST_APP_PASSWORD"])
        compose("run", "--rm", "--no-deps", "backend", "python", "-c", CHECK)
        print("Shared TLS, bootstrap and privilege separation OK")
    finally:
        compose("down", "--volumes", "--remove-orphans", "--rmi", "local")


if __name__ == "__main__":
    with TemporaryDirectory(dir="/dev/shm") as temp:
        run(Path(temp))
