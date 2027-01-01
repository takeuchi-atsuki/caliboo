"""一時証明書とPostgreSQLで、共有DBのTLSとDDL/DML権限分離を検証する（Linux CI）。"""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "deploy/docker"

DEVELOPERS = tuple(f"developer_{number}" for number in range(1, 6))
LOCKED = """
DO $$
BEGIN
    IF current_setting('listen_addresses') <> ''
       OR current_setting('server_version_num')::int / 10000 <> 18
       OR EXISTS (SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)
       OR EXISTS (SELECT FROM pg_authid WHERE rolpassword IS NOT NULL)
       OR EXISTS (SELECT FROM pg_roles WHERE rolcanlogin AND rolname <> 'postgres')
       OR (SELECT count(*) FROM pg_roles WHERE rolname LIKE 'developer_%'
           AND pg_has_role(oid, 'caliboo_runtime', 'member')) <> 5
       OR EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public') THEN
        RAISE EXCEPTION 'Unexpected team database state';
    END IF;
END $$;
"""


def run(directory: Path) -> None:
    project = "caliboo-tls-" + secrets.token_hex(10)
    env = dict(os.environ, CALIBOO_SERVER_TLS_DIR=str(directory),
               TEST_DDL_PASSWORD=secrets.token_hex(32))
    env.pop("CALIBOO_DATABASE_URL", None)
    base = ["docker", "compose", "-p", project, "--env-file", str(CONFIG / "compose-vars"),
            "-f", str(CONFIG / "compose.server.yaml"), "-f", str(CONFIG / "compose.shared.yaml")]
    overlay = ["-f", str(CONFIG / "compose.tls-test.yaml")]
    admin = ["exec", "-T", "--user", "postgres"]
    psql = ["database", "psql", "-X", "-U", "postgres", "-v", "ON_ERROR_STOP=1",
            "-d", "caliboo_shared"]

    def compose(
        *args: str,
        stdin: str | None = None, succeeds: bool = True, database_url: str | None = None,
    ) -> None:
        # 各クライアントが受け取る接続先は自分のロールだけ。並行処理で環境を共有しない。
        settings = env if database_url is None else dict(env, CALIBOO_DATABASE_URL=database_url)
        result = subprocess.run([*base, *overlay, *args], input=stdin, text=True, check=succeeds,
                                capture_output=not succeeds, env=settings)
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
        compose("build", "--quiet", "backend", "database")
        compose("up", "-d", "--wait", "--wait-timeout", "120", "database")
        compose(*admin, *psql, stdin=LOCKED)
        print("Private PostgreSQL 18 bootstrap, disabled logins and empty database OK")
        overlay[:0] = ["-f", str(CONFIG / "compose.server-tls.yaml")]
        compose("up", "-d", "--wait", "--wait-timeout", "120", "database")
        # TLS 検証を外したクライアントがパスワード認証に進むこと自体を禁止する。
        plain = subprocess.run(
            [*base, *overlay, *admin, "database", "psql", "-Xw",
             "host=127.0.0.1 dbname=caliboo_shared user=caliboo_migrator sslmode=disable",
             "-c", "SELECT 1"], text=True, capture_output=True, env=env,
        )
        if plain.returncode != 2 or "pg_hba.conf rejects connection" not in plain.stderr:
            raise RuntimeError("暗号化しない TCP 接続が拒否されませんでした")
        print("Unencrypted PostgreSQL connection rejected")
        compose(*admin, "-e", "TEST_DDL_PASSWORD", *psql,
                stdin="\\getenv ddl_password TEST_DDL_PASSWORD\n"
                "ALTER ROLE caliboo_migrator LOGIN PASSWORD :'ddl_password';\n")
        ddl = url("caliboo_migrator", env.pop("TEST_DDL_PASSWORD"))
        migrate = ["run", "--rm", "--no-deps", "backend", "python", "-m", "caliboo_api.migrate"]
        compose(*migrate, "upgrade", "--shared", succeeds=False,
                database_url=ddl.replace("/run/test-root.crt", "system"))
        compose(*migrate, "upgrade", "--shared", database_url=ddl)
        compose(*admin, *psql, "-c", "SET ROLE caliboo_migrator",
                "-f", "/opt/caliboo/shared-access.sql")
        addresses = {}
        for name in DEVELOPERS:
            env["TEST_APP_PASSWORD"] = secrets.token_hex(32)
            compose(*admin, "-e", "TEST_APP_PASSWORD", *psql,
                    stdin="\\getenv app_password TEST_APP_PASSWORD\n"
                    f"ALTER ROLE {name} LOGIN PASSWORD :'app_password';\n")
            addresses[name] = url(name, env.pop("TEST_APP_PASSWORD"))

        client = Path(__file__).with_name("ci_shared_client.py").read_text("utf-8")

        def check(name: str, phase: str) -> None:
            compose("run", "--rm", "--no-deps", "-T", "backend", "python", "-", phase, name,
                    *DEVELOPERS, stdin=client, database_url=addresses[name])

        # 5人が個別に書き込んだ後、全員が新しい接続で同一の記録を読めることを確認する。
        with ThreadPoolExecutor(max_workers=len(DEVELOPERS)) as pool:
            for phase in ("write", "verify"):
                tasks = [pool.submit(check, name, phase) for name in DEVELOPERS]
                for task in tasks:
                    task.result()
        print("Shared TLS, bootstrap and privilege separation OK for five developers")
    finally:
        compose("down", "--volumes", "--remove-orphans", "--rmi", "local")


if __name__ == "__main__":
    with TemporaryDirectory(dir="/dev/shm") as temp:
        run(Path(temp))
