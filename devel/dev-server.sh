#!/bin/bash
#
# フロントエンド（Vite）とバックエンド（uvicorn）の開発サーバーを
# まとめて起動するスクリプト。
#
# 使い方:
#   bash ./devel/dev-server.sh   (初回は先に bash ./devel/setup.sh を実行する)
#   Ctrl+C で両サーバーを一括停止する。
#
# 環境変数:
#   PYTHON  バックエンドの起動に優先して使うPythonコマンド(setup.sh と同じ指定)

set -euo pipefail

# ----------------------------------------
# パス解決
# ----------------------------------------

script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(dirname "$script_dir")"

# ----------------------------------------
# 実行環境の選択・確認
# ----------------------------------------

# NOTE: devel/setup.sh は実行環境やオプションにより backend/.venv か現在の python3
#       (PYTHON 指定時はそのPython)へインストールする。候補を順に試し、
#       バックエンドを import できた最初のPythonを使う。
#       -P はカレントディレクトリを sys.path に入れず、未インストールの誤判定を防ぐ。
backend_python=""
import_errors=""
for candidate in ${PYTHON:+"$PYTHON"} "$repo_root/backend/.venv/bin/python" python3; do
  if ! command -v "$candidate" >/dev/null 2>&1; then
    continue
  fi
  if import_error="$("$candidate" -P -c 'import caliboo_api.main, uvicorn' 2>&1)"; then
    backend_python="$candidate"
    break
  fi
  import_errors+="  $candidate: $(printf '%s\n' "$import_error" | tail -n 1)"$'\n'
done

if [ -z "$backend_python" ]; then
  echo "ERROR: バックエンドを起動できるPythonが見つかりません。" >&2
  printf '%s' "$import_errors" >&2
  echo "先に bash ./devel/setup.sh を実行してください(PYTHON を指定してセットアップした場合は起動時も同じ PYTHON を指定する)。" >&2
  exit 1
fi
if [ ! -x "$repo_root/frontend/node_modules/.bin/vite" ]; then
  echo "ERROR: フロントエンドの依存が未インストールです。先に bash ./devel/setup.sh を実行してください。" >&2
  exit 1
fi

# ----------------------------------------
# ローカルの既定DBのみ適用する。共有DBへのDDLはGitHub Actionsに限定する。
# ----------------------------------------
node "$script_dir/check-node.cjs"
if [[ -z "${CALIBOO_DATABASE_URL+x}${CALIBOO_DATABASE_URL_FILE+x}" ]]; then
  "$backend_python" -m caliboo_api.migrate upgrade
else
  "$backend_python" -m caliboo_api.migrate check
fi

# !NOTE: リローダーの子プロセスまで終了し、呼び出し元のシェルにはシグナルを送らない。
exec "$backend_python" - "$repo_root" <<'PY'
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def interrupt(_signum, _frame):
    raise KeyboardInterrupt


root = Path(sys.argv[1])
signal.signal(signal.SIGTERM, interrupt)
signal.signal(signal.SIGHUP, interrupt)
servers = []
try:
    for directory, command in [
        ("backend", [sys.executable, "-m", "uvicorn", "caliboo_api.main:app",
                     "--reload", "--reload-dir", "src", "--port", "8000"]),
        ("frontend", ["./node_modules/.bin/vite", "--host", "127.0.0.1", "--strictPort"]),
    ]:
        env = os.environ.copy()
        if directory == "frontend":
            for name in ("PGPASSWORD", "CALIBOO_DATABASE_URL", "CALIBOO_DATABASE_URL_FILE"):
                env.pop(name, None)
        servers.append(subprocess.Popen(command, cwd=root / directory, start_new_session=True,
                                        stdin=subprocess.DEVNULL, env=env))
    while all(server.poll() is None for server in servers):
        time.sleep(0.25)
    sys.exit(next(server.returncode for server in servers if server.returncode is not None))
except KeyboardInterrupt:
    sys.exit(130)
finally:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for server in servers:
            try:
                os.killpg(server.pid, sig)
            except ProcessLookupError:
                pass
        for server in servers:
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                continue
PY
