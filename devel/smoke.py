"""配布ZIPだけで起動し、実ブラウザーから提出した日報を再起動後に確認する。"""

import argparse
from contextlib import closing
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

from package import build, verify


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def check_ports_closed(ports: set[int]) -> None:
    deadline = time.monotonic() + 15
    while ports and time.monotonic() < deadline:
        for port in ports.copy():
            try:
                with closing(socket.create_connection(("127.0.0.1", port), timeout=1)):
                    pass
            except ConnectionRefusedError:
                ports.remove(port)
        if ports:
            time.sleep(0.25)
    if ports:
        raise RuntimeError(f"ポートが解放されていません {ports}")
    print("Docker services stopped. Both ports closed.")


def smoke(root: Path) -> None:
    marker = "smoke-" + secrets.token_hex(12)
    db_port = free_port()
    web_port = free_port()
    while db_port == web_port:
        web_port = free_port()
    env = dict(os.environ, CALIBOO_DB_PORT=str(db_port), CALIBOO_WEB_PORT=str(web_port),
               PGPASSWORD=secrets.token_hex(32), CALIBOO_DEMO_SEED="true")
    base = ["docker", "compose", "-p", "caliboo-" + marker, "--env-file",
            "deploy/docker/compose-vars", "-f", "deploy/docker/compose.yaml",
            "-f", "deploy/docker/compose.smoke.yaml", "--profile", "smoke"]

    def compose(*args: str, capture: bool = False) -> str:
        result = subprocess.run([*base, *args], cwd=root, env=env, check=True, text=True,
                                stdout=subprocess.PIPE if capture else None)
        return result.stdout.strip() if capture else ""

    print(f"Smoke project {marker} on loopback ports {web_port}, {db_port}", flush=True)
    try:
        compose("config", "--quiet")
        compose("build", "--quiet", "browser", "frontend", "backend", "migrate")
        for mode in ("submit", "verify"):
            if mode == "verify":
                # !NOTE: 一度コンテナを破棄し、名前付きボリュームだけを引き継ぐ。
                compose("down")
            compose("up", "-d", "--wait", "--wait-timeout", "180", "frontend")
            compose("run", "--rm", "--no-deps", "browser", mode, marker)
            count = compose(
                "exec", "-T", "db", "psql", "-U", "caliboo", "-d", "caliboo", "-Atc",
                "SELECT count(*) FROM reports JOIN users ON reports.user_id = users.id "
                f"WHERE login_id = 'yuki' AND status = 'submitted' AND keep = '{marker}'",
                capture=True,
            )
            if count != "1":
                raise RuntimeError("検証用日報の件数が一致しません")
    finally:
        try:
            compose("down", "--volumes", "--remove-orphans", "--rmi", "local")
        finally:
            check_ports_closed({db_port, web_port})


def interrupt(_signum, _frame) -> None:
    raise KeyboardInterrupt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?")
    archive = parser.parse_args().archive or build()
    verify(archive)
    signal.signal(signal.SIGTERM, interrupt)
    with TemporaryDirectory(prefix="caliboo-") as scratch:
        with ZipFile(archive) as package:
            package.extractall(scratch)
        smoke(Path(scratch) / "Caliboo")


if __name__ == "__main__":
    main()
