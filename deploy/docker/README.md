# Dockerによるローカル検証環境

Docker EngineとComposeを用い、ビルド済みの画面とAPIを同一オリジンで実行します。公開開発用シードを使用し、ComposeのポートはこのPCのループバックにのみバインドします。別途設けた中継により同じLANの端末から利用できます。インターネット公開や本番運用向けの設定ではありません。

リポジトリのルートで実行します。Windows PowerShellからWSLのDockerを使う場合は各コマンドの先頭に `wsl --exec` を付けてください。

```bash
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml up -d --build
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml ps
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml logs -f
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml down
```

ブラウザで <http://localhost:8080/> を開き、README記載の開発用アカウントでログインします。`down` はSQLiteを保存する名前付きボリュームを残します。`down -v` は保存データを削除するため、データが不要な場合だけ使ってください。

ソースを変更した後は `up -d --build` を再実行します。開発サーバーの自動リロードはありません。各コンテナは異常終了やDockerの再起動後に再起動しますが、PC起動時に利用するにはDocker自体が起動している必要があります。`down` で停止した場合は再度 `up -d` で起動します。APIと画像へのアクセスはnginxがバックエンドへ転送します。バックエンド自体はホストへ公開しません。

このPCでは、Windowsログオン時にUbuntuを維持するタスク `Caliboo-WSL-keepalive` を登録しています。ログオン後、Dockerとコンテナの復帰を想定しています。PCのシャットダウン中、スリープ中、またはログオン前は利用できません。タスクの登録と起動は確認済みですが、PCを再起動しての実試験は未実施です。自動起動が不要になった場合はPowerShellで `Unregister-ScheduledTask -TaskName Caliboo-WSL-keepalive` を実行して削除できます。

> [!NOTE]
> Composeの暗黙の環境変数ファイル読み込みを避けるため、全コマンドで `--env-file deploy/docker/compose-vars` を指定します。ビルドコンテキストは `.dockerignore` で必要なソースに限定し、`public/` と `.env` 系ファイルは含めません。このため `public/` に依存する追加アセットはこの構成には含まれません。

## スマートフォンからの接続

このPCでは、同じLANからの接続を `lan-proxy.cjs` が `8081` 番ポートで受け付け、Composeの画面へ中継します。Windowsログオン時に `Caliboo-LAN-Proxy` タスクが中継を開始する設定です。タスクの登録と起動は確認しましたが、再ログオンの実試験は未実施です。現在のPCのLANアドレスは `192.168.1.3` なので、同じネットワークのスマートフォンで <http://192.168.1.3:8081/> を開いてください。PCのアドレスが変わった場合は `ipconfig` の有線LANのIPv4アドレスを確認します。中継は `192.168.1.0/24` からの接続のみ受け付けます。LANのアドレス帯が変わった場合は中継とファイアウォールの設定変更が必要です。

Windowsファイアウォールにこのポートへの受信許可が必要な場合は、管理者権限のPowerShellで次を実行します。この規則はまだ登録していません。ネットワークの分類が変わった場合は `-Profile` を見直してください。

```powershell
New-NetFirewallRule -DisplayName 'Caliboo LAN Proxy' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8081 -RemoteAddress 192.168.1.0/24 -Profile Public -Program 'C:\Users\kitunekko\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
```

スマートフォンとPCが同じLANにあり、Wi-Fiの端末間通信が許可されている必要があります。通信はHTTPで暗号化されず、開発用の既知の認証情報を使うため、信頼できるLANに限定してください。中継を停止するには `Stop-ScheduledTask -TaskName Caliboo-LAN-Proxy`、自動起動を解除するには停止後に `Unregister-ScheduledTask -TaskName Caliboo-LAN-Proxy` を実行します。作成したファイアウォール規則も不要になった場合は、管理者権限のPowerShellで `Remove-NetFirewallRule -DisplayName 'Caliboo LAN Proxy'` を実行します。

インターネット公開には、公開範囲、HTTPS、認証、デモデータの排除、バックアップ、運用基盤を別途決める必要があります。SQLiteのボリュームはこのCompose環境専用で、既存のローカルDBとは共有されません。
