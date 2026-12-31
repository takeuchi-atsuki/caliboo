# Caliboo

Calibooは、新人研修向けの学習支援アプリです。日報、OJT相談、資格勉強、課題演習を通じて、新入社員の学習と講師の育成支援をつなぎます。画面・業務フローと強み解析のPoCを進めています。

## 主な機能

| 機能 | 内容 |
| --- | --- |
| ホーム・強み | 学習の進捗と承認済みの強みを表示 |
| 日報 | Keep / Problem / Tryときもちを記録 |
| OJT相談 | 部署別の相談、資料検索、講師への相談依頼と返信 |
| 資格勉強 | 分野別クイズと学習サポートチャット |
| 課題演習 | 課題の作成・配信、回答、講師のフィードバック、JavaScriptワークスペース |
| 次の一歩 | 本人が行動と期限を決め、実践と振り返りを記録 |
| 強み解析PoC | デモや外部から取り込んだ結果を使った解析・レビュー |
| ユーザー管理 | アカウント・配属の管理、パスワード変更と再設定 |

利用者のロールは新入社員が`member`、講師が`admin`です。

## AI機能

OJTは部署資料の検索と原文引用に対応し、学習チャットは公開問題と直近の会話を使います。既定の手動モードではCodexセッションの結果を取り込みます。`CALIBOO_AI_PROVIDER=openai`とモデル・キーを設定すると、強み解析や個人別課題案などを自動処理できます。本人への公開・課題配信には講師の承認が必要です。

詳細は[OJT](docs/grounded-ojt.md)、[学習チャット](docs/contextual-study-chat.md)、[AI設定](docs/ai-provider.md)、[自動処理と復旧](docs/ai-worker.md)、[ローカルLLMによる強み解析](docs/local-llm-strengths.md)を参照してください。

## 技術構成

フロントエンドはReact・TypeScript・Vite・MUI、バックエンドはPython・FastAPI・SQLAlchemyで構成し、SQLiteにデータを保存します。認証にはHttpOnly Cookieを使います。詳細は[アーキテクチャ](docs/architecture.md)を参照してください。

## セットアップと起動

ローカル環境またはDev Containerの手順は[インストールガイド](docs/installation.md)を参照してください。依存関係が準備済みの場合は、リポジトリのルートから次を実行します。

```bash
bash ./devel/dev-server.sh
```

## 開発・検証コマンド

静的解析、テスト、ビルド、ディレクトリ構成は[開発者ガイド](docs/development.md)を参照してください。

## 関連ドキュメント

- [API仕様](docs/api.md)
- [部署別OJTフレームワーク](docs/ojt-framework.md)
- [画面仕様](docs/screens/)
- [追加機能の実装仕様](docs/backlog-implementation.md)
- [UI改善仕様](docs/ui-refresh.md)
- [総合テスト観点](docs/test-perspectives.md)
- [手動テストケース](docs/manual-test-cases.md)
- [開発用スクリプト](devel/README.md)
- [バックログ](BACKLOG.md)
- [開発ルール](AGENTS.md)
