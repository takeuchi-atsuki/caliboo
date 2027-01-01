# Docker Compose での起動

[インストールガイド](../../docs/installation.md) と [共有 DB の設定](../../docs/database.md) を参照してください。通常は Windows の `.\devel\caliboo.ps1 start` または macOS・Git Bash の `bash devel/caliboo.sh start` を使います。

| ファイル | 用途 |
| --- | --- |
| [compose.yaml](compose.yaml) | PC ごとの DB、移行、API、画面、テスト |
| [compose.shared.yaml](compose.shared.yaml) | 外部の共有 DB に実行権限だけで接続する API と画面 |
| [compose.server.yaml](compose.server.yaml) | [常時稼働サーバー](README.server.md) の初期化。TCP は無効 |
| [compose.server-tls.yaml](compose.server-tls.yaml) | 証明書を指定し、サーバー内のループバックへ TLS 専用ポートを転送 |
| [compose.smoke.yaml](compose.smoke.yaml) | 配布 ZIP のブラウザー検証専用 |
| [compose.tls-test.yaml](compose.tls-test.yaml) | サーバーと共有クライアントの設定に重ね、ホストへのポート転送を解除する Linux CI 用の設定 |
| [init.sql](init.sql) | 新しいローカルボリュームにアプリ用・テスト用の DB とロールを作成 |
| [shared-access.sql](shared-access.sql) | 専用の共有 DB に実行権限を付与 |

ローカルの [起動順](https://docs.docker.com/compose/how-tos/startup-order/) は PostgreSQL 18 の稼働確認、移行の正常終了、API の稼働確認、Nginx です。既定の公開先は [画面](http://127.0.0.1:8082/) と DB の `127.0.0.1:55432` です。API は内部ネットワークの `backend:8000` に置き、Nginx が `/api/` と `/quiz-assets/` を転送します。

## 開発用の別環境を作る

作業ツリーやデモ用途を分ける場合は、プロジェクト名と両ポートを変えます。ボリュームも別になります。次は Bash での例です。

```bash
export COMPOSE_PROJECT_NAME=caliboo-demo2
export CALIBOO_DB_PORT=55433 CALIBOO_WEB_PORT=8083
bash devel/caliboo.sh start
bash devel/caliboo.sh status
bash devel/caliboo.sh down
unset COMPOSE_PROJECT_NAME CALIBOO_DB_PORT CALIBOO_WEB_PORT
```

PowerShell では `$env:COMPOSE_PROJECT_NAME = 'caliboo-demo2'` のように設定できます。停止まで同じターミナルで操作してください。`down` 後もデータは保持されます。大切なデータがある環境でボリュームを削除しないでください。

## 既存の LAN 確認用プロキシ

`lan-proxy.cjs` は従来の `192.168.1.*` の端末向け補助ツールです。自動起動しません。必要な場合に限り、隔離した検証 LAN で合成データのローカル版を使い、ファイアウォールを確認して `node deploy/docker/lan-proxy.cjs` を実行します。TCP 8081 から `127.0.0.1` の `CALIBOO_WEB_PORT`（既定 8082）に転送します。検証後は Ctrl+C で止めます。HTTP 通信のため、共有 DB 接続時や実データを含む環境で使用しないでください。
