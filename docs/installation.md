# インストールガイド

## 使い方を選ぶ

まずは各自の PC だけで開発できます。共有 DB の接続先、GitHub の Secret、外部 AI キーの設定は不要です。通常の `start` でローカルの PostgreSQL 18 に最新のマイグレーションを適用し、画面と API を起動します。各 PC のデータは独立しています。

| 目的 | 必要なもの | データの場所 |
| --- | --- | --- |
| 配布 ZIP をそのまま起動 | Docker Desktop または WSL 内の Docker Engine と Compose v2 以降 | PC ごとの名前付きボリューム |
| コードを変更して自動リロード | 上記と Python 3.12、Node.js 24.15 以上の 24.x、npm、Bash | 同じ PC の PostgreSQL |
| VS Code で依存関係もコンテナ化 | Docker Desktop、VS Code、Dev Containers 拡張 | 開発コンテナ専用ボリューム |
| 3〜5 人で同じ記録を閲覧 | Docker Desktop と管理者から受け取った個別の接続権限 | [共有 PostgreSQL](database.md) |

Windows では Linux コンテナを有効にし、macOS では CPU に合う [Docker Desktop](https://docs.docker.com/get-started/get-docker/) を使用してください。初回ビルドにはインターネット接続が必要です。

> [!IMPORTANT]
> 旧 SQLite の日報などを引き継ぐ場合は、先に [移行手順](database.md) を実施してください。通常起動でデモデータが入った DB には取り込めません。

## 配布 ZIP から起動する

1. ZIP を書き込み可能な短いパスへ展開します。Git を使う場合は対象ブランチをチェックアウトします。
2. `README.md` と `deploy/` があるルートでターミナルを開きます。Docker が WSL の Ubuntu 内だけにある場合は、ここで PowerShell から `wsl.exe -d Ubuntu` を実行します。Docker が動くターミナルで `docker version` と `docker compose version` を確認します。
3. 以下のどちらかを実行します。初回はローカル専用の長いランダムな DB パスワードを決め、パスワードマネージャーに保存します。同じボリュームでは毎回同じ値を入力します。入力は画面に表示されません。

### Windows PowerShell と Docker Desktop

```powershell
.\devel\caliboo.ps1 start
.\devel\caliboo.ps1 status
```

組織の実行ポリシーで PowerShell スクリプトが制限されている場合は Git Bash を利用できます。ポリシー変更は不要です。

### macOS・Git Bash・WSL

WSL 内の Docker Engine を使う場合は、起動中も Ubuntu のターミナルを開いたままにします。終了時は同じ場所で `bash devel/caliboo.sh down` を実行してから `exit` で戻ります。

```bash
bash devel/caliboo.sh start
bash devel/caliboo.sh status
```

### ブラウザーで確認する

`db` と `backend` が healthy、`migrate` が終了コード 0、`frontend` が起動中になったら [アプリ](http://127.0.0.1:8082/) にアクセスします。マイグレーションは完了時に終了するサービスです。

| 開発用ロール | ログイン ID | デモ用パスワード |
| --- | --- | --- |
| 新入社員 | `yuki` | `caliboo-yuki` |
| 講師 | `sensei` | `caliboo-sensei` |

これは初回に投入される [開発用アカウント](../backend/src/caliboo_api/data/seed/user_seed.py) です。共有環境では管理者から発行されたアカウントを使います。

「日報」で Keep、Problem、Try を入力し、提出後に履歴の日付から本文を開きます。ログアウトしてブラウザーを閉じ、以下のコマンドで停止します。

| 操作 | Windows PowerShell | macOS・Git Bash・WSL |
| --- | --- | --- |
| DB と移行だけ | `.\devel\caliboo.ps1 db` | `bash devel/caliboo.sh db` |
| スキーマの整合性検査 | `.\devel\caliboo.ps1 check` | `bash devel/caliboo.sh check` |
| バックエンド全テスト | `.\devel\caliboo.ps1 test` | `bash devel/caliboo.sh test` |
| 停止 | `.\devel\caliboo.ps1 down` | `bash devel/caliboo.sh down` |

Docker で起動した画面と API にソースの変更を反映するには、もう一度 `start` を実行します。編集のたびに自動で反映する場合は [ホストでコードを編集する](#ホストでコードを編集する) か [Dev Container](#dev-container-で開発する) を使います。

`down` はコンテナとネットワークを停止・削除し、PostgreSQL のボリュームを残します。次の `start` で提出済みの日報を確認できます。テスト中に起動した DB も利用後は `down` で止めます。

## ローカル DB を直接確認する

DB クライアントではホストを `127.0.0.1`、ポートを `55432`、DB 名とユーザー名をともに `caliboo` とし、起動時のパスワードを入力します。テスト専用の DB とロールはともに `caliboo_test` です。両 DB の接続権限は分かれています。ローカル専用設定のため他 PC からの直接接続は受け付けません。

```bash
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml exec db psql -U caliboo -d caliboo
```

`SELECT version_num FROM alembic_version;` で現在の版を確認し、`\q` で終了します。DB を初期化せずにデモ環境を分けたい場合は [Compose の使い分け](../deploy/docker/README.md) を参照してください。

## ホストでコードを編集する

Docker 版の画面・API を止め、上表の `db` を実行します。初回のみ依存関係を入れます。Windows は Git Bash と Windows 版 Python・Node.js を使います。macOS と WSL では `python3` を使用し、必要に応じて `PYTHON=python3.12` を指定します。

```bash
# Windows の Git Bash
bash devel/windows/setup-windows.sh
source backend/.venv/Scripts/activate

# macOS・WSL
bash devel/setup.sh --venv
source backend/.venv/bin/activate
```

次は同じ Bash でローカル DB 用のパスワードを入力します。共有 DB 用の URL やパスワードはこの端末に設定しません。

```bash
IFS= read -rs -p 'Local PostgreSQL password: ' PGPASSWORD
echo
export PGPASSWORD

# Windows の Git Bash
bash devel/windows/dev-server-windows.sh

# macOS・WSL
bash devel/dev-server.sh
```

[画面](http://127.0.0.1:5173/) と [API 仕様](http://127.0.0.1:8000/docs) を開けます。Vite が `/api` を同一オリジンで転送します。開発サーバーは Ctrl+C で終了します。[検証コマンド](development.md) を終えたら `unset PGPASSWORD` と上表の `down` を実行してください。OS を切り替える場合は別の作業ツリーでセットアップし、仮想環境や `node_modules` は共有しません。

## Dev Container で開発する

1. 同じポートを使っている通常の Compose を `down` で停止します。VS Code のプロセスが起動時に `PGPASSWORD` を取得できるようにします。上記の非表示入力後に Bash から `code .` を実行する方法があります。別の VS Code プロセスが起動中の場合、環境変数の継承に注意してください。
2. 「Dev Containers: Reopen in Container」を実行します。DB の準備、移行、Python 仮想環境と npm のセットアップが行われます。SSH 鍵は任意で、配布 ZIP に個人設定は含まれません。
3. コンテナ内で `bash devel/dev-server.sh` を実行します。VS Code の「ポート」で `5173` と `8000` を確認してください。コンテナ内の DB 接続は `db:5432`、ホストからは `127.0.0.1:55432` です。
4. Ctrl+C で停止し、「Close Remote Connection」で閉じます。元のシェルから `unset PGPASSWORD` で値を消します。

## トラブルシュート

| 症状 | 確認 |
| --- | --- |
| ポートが使用中 | `CALIBOO_WEB_PORT` または `CALIBOO_DB_PORT` を空きポートに変え、起動・停止に同じ設定を使う。ホスト開発の接続 URL も [DB ガイド](database.md) に従い合わせる |
| パスワード認証失敗 | ボリューム作成時の値を確認する。再起動時の入力だけでは既存ロールの値は変更されない |
| 移行失敗 | `status` と `docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml logs migrate` を確認し、接続・権限・履歴を修復して再実行する |
| 新しいコードで起動できない | 同じブランチの `start` または `db` で更新する。共有 DB は管理者に GitHub Actions の結果を確認してもらう |
| 依存関係が合わない | 対象 OS 用セットアップを再実行する。Node.js は 24.15 以上の 24.x を推奨 |

詳しくは [開発者ガイド](development.md)、[配布手順](../devel/README.md)、[DB の移行と運用](database.md) を参照してください。
