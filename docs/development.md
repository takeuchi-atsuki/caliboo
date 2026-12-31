# 開発者ガイド

## 開発・検証コマンド

[インストールガイド](installation.md) に沿ってローカル DB を起動し、仮想環境と `PGPASSWORD` を有効にしてルートから実行します。Windows は Git Bash を使います。共有 DB を指す変数は設定しないでください。スキーマの変更は [DB ガイド](database.md) を参照してください。

### バックエンド

```bash
# 静的解析
(cd backend && python -m flake8 src tests)
(cd backend && python -m mypy src && python -m bandit -q -r src)
(cd backend && python -m pip check && python -m pip_audit --local --skip-editable)
(cd backend && python -m build)
python -m caliboo_api.migrate check

# 単体テスト・カバレッジ
(cd backend && python -m pytest --disable-socket tests/unit/ --cov=caliboo_api --cov=src/caliboo_api --cov-report=term-missing --cov-fail-under=95)

# 統合テスト
(cd backend && python -m pytest --disable-socket tests/integration/)
```

> [!NOTE]
> Alembic がファイル名で直接ロードする履歴も計測するため、パッケージ名とソースパスの両方を指定します。テストは Python の外部接続を禁止し、Windows のイベントループには 127.0.0.1 のみを許可します。libpq からローカルの `caliboo_test` に接続します。毎回独立したスキーマに実際の移行を適用し、終了時に破棄します。

### フロントエンド

```bash
# 型検査
(cd frontend && npm run lint && npm audit)

# テスト・カバレッジ
(cd frontend && npm run test:coverage)

# ビルド
(cd frontend && npm run build)
```

カバレッジの基準は95%以上です。フロントエンドの計測対象・しきい値は[テスト設定](../frontend/vite.config.ts)、変更時の確認手順は[開発ルール](../AGENTS.md)を参照してください。画面操作の確認項目は[手動テストケース](manual-test-cases.md)にまとめています。

### 配布と補助ツール

```bash
python -m pytest --disable-socket .codex/hooks/ devel/test_package.py devel/poc_takeuchi/users/
python devel/poc_takeuchi/sql/run.py
python devel/smoke.py
```

最後のコマンドは新しい ZIP を展開し、独立した Compose と Chromium でログイン、日報提出、再起動後の詳細表示、ログアウト、ポート解放を確認します。Linux の CI では `python devel/ci_shared.py` で共有用 TLS と DB 権限も検証します。両方とも実データや外部 AI は使いません。

## ディレクトリ構成

```text
backend/
  src/caliboo_api/   API・認証・データアクセス・解析処理
  tests/            単体テスト・統合テスト
  src/caliboo_api/migrations/   Alembic の移行履歴
deploy/docker/      PostgreSQL・API・画面・共有接続の Compose
.github/workflows/  PR 検証とマージ後のマイグレーション
frontend/
  src/              画面・共通コンポーネント・APIクライアント
docs/               設計・画面仕様・テスト資料
devel/              セットアップ・起動・配布用スクリプト
.devcontainer/      Dev Container設定
.codex/             開発支援用のルール・スキル・エージェント設定
AGENTS.md           開発ルール
BACKLOG.md          課題・対応状況
```
## 関連資料

- [アーキテクチャ](architecture.md)
- [API仕様](api.md)
- [総合テスト観点](test-perspectives.md)
- [手動テストケース](manual-test-cases.md)
- [開発用スクリプト](../devel/README.md)
