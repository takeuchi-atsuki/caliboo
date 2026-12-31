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
ROLES = r"""
\getenv ddl_password TEST_DDL_PASSWORD
CREATE ROLE caliboo_migrator LOGIN PASSWORD :'ddl_password';
CREATE ROLE caliboo_runtime NOLOGIN;
CREATE DATABASE caliboo_shared OWNER caliboo_migrator;
REVOKE ALL ON DATABASE caliboo_shared FROM PUBLIC;
GRANT CONNECT ON DATABASE caliboo_shared TO caliboo_migrator;
"""


def run(directory: Path) -> None:
    project = "caliboo-tls-" + secrets.token_hex(10)
    env = dict(os.environ, CALIBOO_TEST_TLS_DIR=str(directory),
               CALIBOO_TEST_SETUP_PASSWORD=secrets.token_hex(32),
               TEST_DDL_PASSWORD=secrets.token_hex(32))
    env.pop("CALIBOO_DATABASE_URL", None)
    base = ["docker", "compose", "-p", project, "--env-file", str(CONFIG / "compose-vars"),
            "-f", str(CONFIG / "compose.shared.yaml"), "-f", str(CONFIG / "compose.tls-test.yaml")]

    def compose(
        *args: str,
        stdin: str | None = None, succeeds: bool = True, database_url: str | None = None,
    ) -> None:
        # 各クライアントが受け取る接続先は自分のロールだけ。並行処理で環境を共有しない。
        settings = env if database_url is None else dict(env, CALIBOO_DATABASE_URL=database_url)
        result = subprocess.run([*base, *args], input=stdin, text=True, check=succeeds,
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
        compose("build", "--quiet", "backend")
        compose("up", "-d", "--wait", "--wait-timeout", "120", "database")
        compose("exec", "-T", "-e", "TEST_DDL_PASSWORD",
                "database", "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", stdin=ROLES)
        ddl = url("caliboo_migrator", env.pop("TEST_DDL_PASSWORD"))
        migrate = ["run", "--rm", "--no-deps", "backend", "python", "-m", "caliboo_api.migrate"]
        compose(*migrate, "upgrade", "--shared", succeeds=False,
                database_url=ddl.replace("/run/test-root.crt", "system"))
        compose(*migrate, "upgrade", "--shared", database_url=ddl)
        compose("exec", "-T", "database", "psql", "-U", "caliboo_migrator",
                "-d", "caliboo_shared", stdin=(CONFIG / "shared-access.sql").read_text("utf-8"))
        addresses = {}
        for name in DEVELOPERS:
            env["TEST_APP_PASSWORD"] = secrets.token_hex(32)
            compose("exec", "-T", "-e", "TEST_APP_PASSWORD", "database", "psql", "-U", "postgres",
                    "-v", "ON_ERROR_STOP=1", stdin="\\getenv app_password TEST_APP_PASSWORD\n"
                    f"CREATE ROLE {name} LOGIN PASSWORD :'app_password' IN ROLE caliboo_runtime;\n")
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
