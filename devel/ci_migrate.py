"""PRの比較元が持つスキーマから、ローカルのテスト専用DB内だけで更新を試す。"""

import argparse
import io
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import text

from caliboo_api.import_sqlite import transfer
from caliboo_api.migrate import migrate, migration_config, migration_transaction
from caliboo_api.testing import isolated_postgres


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("backend/src")
MIGRATIONS = SOURCE / "caliboo_api/migrations"


def check_legacy(previous: Path) -> None:
    # 移行PRでは旧シード処理そのものを使う。空の隔離環境で合成データだけを生成する。
    snapshot = previous / "sample.db"
    subprocess.run(
        [sys.executable, "-P", "-c", "from caliboo_api import db; "
         "db.init_engine('sample.db'); db.bootstrap_db()"],
        check=True, cwd=previous,
        env={**os.environ, "PYTHONPATH": str(previous / SOURCE), "CALIBOO_DEMO_SEED": "true"},
    )
    before = snapshot.read_bytes()
    with isolated_postgres(migrate=False) as url:
        counts = transfer(snapshot, url)
        if (counts != transfer(snapshot, url, verify=True) or not counts["reports"]
                or snapshot.read_bytes() != before):
            raise RuntimeError("旧版のシードデータを移行できませんでした")
        print(f"Verified SQLite import: {len(counts)} tables, {sum(counts.values())} rows")


def check_previous(previous: Path) -> None:
    versions = previous / MIGRATIONS / "versions"
    if not versions.exists():
        check_legacy(previous)
        return
    # !NOTE: 既にmainにあるリビジョンの変更・改名・削除は全て検出する。
    for filename in versions.glob("*.py"):
        if filename.read_bytes() != (ROOT / MIGRATIONS / "versions" / filename.name).read_bytes():
            raise ValueError(f"適用済みリビジョンの変更を検出 {filename.name}")
    previous_head = ScriptDirectory(str(versions.parent)).get_current_head()
    if not previous_head:
        raise RuntimeError("比較元にリビジョンがありません")
    with isolated_postgres(migrate=False) as url:
        with migration_transaction(url) as connection:
            command.upgrade(migration_config(connection), previous_head)
            if connection.scalar(text("SELECT version_num FROM alembic_version")) != previous_head:
                raise RuntimeError("比較元のスキーマを再現できません")
        migrate(url)
        migrate(url, check_only=True)
        print(f"Verified upgrade from {previous_head}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    sha = parser.parse_args().base
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        parser.error("比較元のコミットSHAが必要です")
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", sha, SOURCE.as_posix()], cwd=ROOT,
    )
    with TemporaryDirectory() as scratch, ZipFile(io.BytesIO(archive)) as package:
        package.extractall(scratch)
        check_previous(Path(scratch))


if __name__ == "__main__":
    main()
