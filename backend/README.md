# Caliboo API

Python 3.12 と PostgreSQL 18 を使う FastAPI アプリです。リポジトリからの起動は [インストールガイド](../docs/installation.md)、既存データの取り込みとチーム環境は [DB 運用ガイド](../docs/database.md) を参照してください。

ホストでは仮想環境を有効にして `backend/` で `python -m pip install -c constraints.txt -e ".[dev]"` を実行します。テストは専用の `caliboo_test` に接続します。

| コマンド | 用途 |
| --- | --- |
| `python -m caliboo_api.migrate upgrade` | ローカル DB を最新の履歴へ更新し、モデルとの差分を検査 |
| `python -m caliboo_api.migrate check` | 最新版との一致を確認 |
| `python -m caliboo_api.import_sqlite --help` | 旧 SQLite から一度だけ引き継ぐ場合の引数 |
| `python -m uvicorn caliboo_api.main:app --port 8000` | 既に移行済みの DB で API を起動 |

共有 DB の DDL は GitHub Actions が実行します。接続資格情報をコマンド引数、リポジトリ、ログに残さないでください。
