# 開発者ガイド

## 開発・検証コマンド

コマンドはリポジトリのルートで実行します。ローカル環境で`--venv`によるセットアップを行った場合は、検証前に仮想環境を有効にします。

```bash
source backend/.venv/bin/activate
```

### バックエンド

```bash
# 静的解析
(cd backend && python3 -m flake8 src tests)

# 単体テスト・カバレッジ
(cd backend && python3 -m pytest --disable-socket tests/unit/ --cov=caliboo_api --cov-report=term-missing)

# 統合テスト
(cd backend && python3 -m pytest --disable-socket tests/integration/)
```

### フロントエンド

```bash
# 型検査
(cd frontend && npm run lint)

# テスト・カバレッジ
(cd frontend && npm run test:coverage)

# ビルド
(cd frontend && npm run build)
```

カバレッジの基準は95%以上です。フロントエンドの計測対象・しきい値は[テスト設定](../frontend/vite.config.ts)、変更時の確認手順は[開発ルール](../AGENTS.md)を参照してください。画面操作の確認項目は[手動テストケース](manual-test-cases.md)にまとめています。

## ディレクトリ構成

```text
backend/
  src/caliboo_api/   API・認証・データアクセス・解析処理
  tests/            単体テスト・統合テスト
  var/              SQLiteデータベース（起動時に生成）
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
