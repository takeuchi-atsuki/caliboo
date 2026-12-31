"""旧版 SQLite を読み取り専用で開き、WAL も含めて新しい単一ファイルに複製する。"""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3


def backup(source: Path, destination: Path) -> None:
    uri = source.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as original:
        original.execute("PRAGMA trusted_schema=OFF")
        original.execute("PRAGMA query_only=ON")
        # 既存ファイル（移行元を含む）は決して上書きしない。
        os.close(os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        try:
            with closing(sqlite3.connect(destination)) as snapshot:
                original.backup(snapshot)
                snapshot.execute("PRAGMA journal_mode=DELETE")
                snapshot.execute("PRAGMA trusted_schema=OFF")
                if snapshot.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("複製の整合性を確認できません")
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    backup(args.source, args.destination)
    print("SQLite スナップショットを作成しました。")
