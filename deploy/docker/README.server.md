# 常時稼働サーバーの PostgreSQL 18

対象はサーバーを管理する 1 名です。各開発者の Windows・macOS にはアプリ用 ZIP を配布します。このサーバーが稼働していれば管理者の PC は停止できます。各 PC のローカル DB と PR の検査はサーバー停止中も利用できます。

## 1. 配置先を確認する

Linux の Docker Engine 28.0.0 以降、Compose v2.24.4 以降、暗号化した永続ディスク、別の保管先へのバックアップを用意します。[Docker 28 より前ではループバックに公開したポートに同一ネットワークから到達できる場合があります](https://docs.docker.com/engine/network/port-publishing/)。OS と Docker はセキュリティ更新が適用された版を使います。Docker 管理権限はサーバー管理者だけに与えます。

サーバー専用 ZIP では `Caliboo-Server/`、ソース一式では `deploy/docker/` をカレントディレクトリにします。以下は Bash の例です。サーバー上で直接行う場合は `default` を、管理端末から行う場合は事前に認証した[リモート Docker context](https://docs.docker.com/engine/manage-resources/contexts/) の名前を指定します。

```bash
export CALIBOO_CONTEXT=team-server
docker context ls
docker --context "$CALIBOO_CONTEXT" info --format '{{.Name}} {{.ServerVersion}}'
docker --context "$CALIBOO_CONTEXT" compose version
docker --context "$CALIBOO_CONTEXT" volume ls --filter name=caliboo-team_teamdata
docker --context "$CALIBOO_CONTEXT" ps -a --filter label=com.docker.compose.project=caliboo-team
```

サーバー名が違う、または初回なのに同名のボリューム・コンテナがある場合は既存の管理者に確認してください。未認証の Docker API は公開しません。以降の関数は同じターミナルで使います。

```bash
caliboo_team_db() {
  docker --context "${CALIBOO_CONTEXT:?}" compose -p caliboo-team \
    --env-file compose-vars -f compose.server.yaml "$@"
}
caliboo_team_tls() {
  caliboo_team_db -f compose.server-tls.yaml "$@"
}
```

## 2. 外部接続を閉じたまま初期化する

```bash
caliboo_team_db config --quiet
caliboo_team_db build --pull database
caliboo_team_db up -d --wait --wait-timeout 120 database
caliboo_team_db ps
caliboo_team_db exec -T --user postgres database psql -X -v ON_ERROR_STOP=1 -d caliboo_shared <<'SQL'
SELECT current_database(), current_setting('server_version'),
       current_setting('listen_addresses') = '' AS socket_only;
SELECT rolname, rolcanlogin, rolpassword IS NULL AS no_password
FROM pg_authid WHERE rolname IN ('postgres','caliboo_migrator','caliboo_runtime')
   OR rolname LIKE 'developer_%' ORDER BY rolname;
SELECT count(*) AS public_tables FROM pg_tables WHERE schemaname = 'public';
SQL
```

初回は `healthy`、`socket_only = t`、全対象で `no_password = t`、`public_tables = 0` です。コンテナ内の OS ユーザー `postgres` だけが Unix ソケット経由で管理できます。DB 所有者 `caliboo_migrator`、実行権限グループ `caliboo_runtime` と `developer_1` から `developer_5` まではすべて `NOLOGIN` です。初期化 SQL は新規ボリュームで一度だけ実行されます。ここでいったん停止しても認証情報を GitHub に登録する必要はありません。

## 3. 接続経路と証明書を準備する

- サーバー側の監査・バックアップを有効にします。外部からの TCP 5432、55433 はクラウドと OS の両方で閉じておきます。
- 利用者を限定した VPN 等で、チームの DB 用 DNS 名とポートへの TCP 通信をサーバー上の `127.0.0.1:55433` へ転送します。この構成では TLS は PostgreSQL まで通します。インターネットへのポート転送は行いません。
- 移行を実行する GitHub Actions のジョブと各開発者のアプリコンテナが同じ DNS 名を解決して到達できるようにします。GitHub ホストランナーはそのままでは閉域に入れません。デプロイジョブ専用の接続設定が必要です。PR 用のランナーや開発者に Docker の管理権限を渡しません。
- DNS 名を SAN に含むサーバー証明書と中間証明書を順に収めた `server.crt`、対応する `server.key` を配布物の外に用意します。秘密鍵は管理者だけが読めるようにします。`CALIBOO_SERVER_TLS_DIR` は [Docker デーモンが稼働するサーバー側の絶対パス](https://docs.docker.com/engine/storage/bind-mounts/) です。秘密鍵やパスワードをプロジェクト内に配置しません。

```bash
export CALIBOO_SERVER_TLS_DIR=/etc/caliboo/tls
caliboo_team_tls config --quiet
caliboo_team_tls up -d --wait --wait-timeout 120 database
caliboo_team_tls port database 5432
caliboo_team_tls exec -T --user postgres database psql -X -d caliboo_shared \
  -c 'SHOW ssl' -c 'SELECT error FROM pg_hba_file_rules WHERE error IS NOT NULL'
```

`127.0.0.1:55433`、`ssl = on`、エラー 0 件が期待値です。証明書更新後は `caliboo_team_tls up -d --force-recreate --wait database` で読み直します。TCP 接続を閉じるときは `caliboo_team_db up -d --wait database` で手順 2 の設定に戻します。データやロールは消えません。

## 4. 移行用アカウントだけを有効にする

管理者が次の対話セッションを開始します。[psql のパスワード入力](https://www.postgresql.org/docs/18/app-psql.html) を使います。SQL・履歴・チャット・チケットにパスワードや接続 URL を書きません。

```bash
caliboo_team_tls exec --user postgres database psql -X -v ON_ERROR_STOP=1 -d caliboo_shared
```

```sql
\password caliboo_migrator
ALTER ROLE caliboo_migrator LOGIN;
\q
```

パスワードの設定成功を確認してから `LOGIN` を実行します。GitHub の対象リポジトリで Settings → Environments → `shared-postgresql` を開き、デプロイ可能なブランチが `main` のみであることを確認します。Environment secrets → Add environment secret で Name に `CALIBOO_MIGRATION_URL` を指定します。

Secret には管理者が `postgresql://caliboo_migrator:PASSWORD@HOST:PORT/caliboo_shared?sslmode=verify-full` の形式で登録します。`HOST` は証明書の対象 DNS 名、`PORT` は VPN 側のポートです。パスワード中の予約文字をパーセントエンコードします。システムが信頼する CA を使ってください。独自 CA の場合はランナーとアプリにルート証明書を配布し、各 URL の `sslrootcert` に読み取り可能な絶対パスを指定します。

ローカル開発中は共有 DB の更新が既定で無効です。接続経路、Secret、バックアップの準備が済んだら、Settings → Secrets and variables → Actions → Variables でリポジトリ変数 `CALIBOO_SHARED_MIGRATIONS` を `true` にします。

Actions → Caliboo → Run workflow で `main` を実行するか、次回のマージ後に `Migrate shared PostgreSQL` の成功を確認します。PR では使い捨て DB に対する検証だけを行います。失敗時は原因を修正して `main` のワークフローを再実行します。SQLite から移行する場合はアプリ用 ZIP の `docs/database.md` を参照し、利用者の接続開始前に取り込みと照合を終えます。

## 5. 開発者別のアカウントを有効にする

初回の移行が完了したら、所有者としてテーブルとシーケンスの実行権限を付与します。テーブル作成と移行履歴の更新は開発者へ許可しません。

```bash
caliboo_team_tls exec -T --user postgres database psql -X -v ON_ERROR_STOP=1 \
  -d caliboo_shared -c 'SET ROLE caliboo_migrator' -f /opt/caliboo/shared-access.sql
caliboo_team_tls exec --user postgres database psql -X -v ON_ERROR_STOP=1 -d caliboo_shared
```

```sql
\password developer_1
ALTER ROLE developer_1 LOGIN;
\q
```

利用人数分だけ `developer_2` 以降も別々のパスワードで有効化します。未使用枠は無効のままです。各人には自分の実行用 URL だけを安全な経路で渡します。各自がアプリ用 ZIP から Windows では `.\devel\caliboo.ps1 shared-start`、macOS では `bash devel/caliboo.sh shared-start` を実行します。アプリの初期管理者は `docs/database.md` の手順で作成します。

退任時は該当者の VPN 権限を取り消してから、管理者が対象ロールを確認し、次の例のようにログインと既存接続を止めます。再利用時は新しいパスワードを設定してください。

```sql
ALTER ROLE developer_1 NOLOGIN PASSWORD NULL;
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'developer_1';
```

## 6. バックアップと保守

管理端末の配布フォルダー外で、アクセス制限した暗号化ストレージをバックアップ先にします。次の Bash の例では `BACKUP_DIR` を既存の保管先の絶対パスに設定しておきます。リモート context の場合も出力先はコマンドを実行した端末です。

```bash
(
  set -euC
  umask 077
  backup="${BACKUP_DIR:?}/caliboo-$(date -u +%Y%m%dT%H%M%SZ).dump"
  caliboo_team_tls exec -T --user postgres database pg_dump -Fc -d caliboo_shared > "$backup"
  caliboo_team_tls exec -T --user postgres database pg_restore --list < "$backup" >/dev/null
)
```

- 定期実行と保存期間を管理者が設定します。`pg_restore --list` は目録確認です。別の隔離した空の PostgreSQL 18 で同じロールを用意し、`pg_restore --exit-on-error -d caliboo_shared` で復元し、件数・移行履歴・権限・アプリ動作を確認します。DB のダンプにはロールのパスワードが含まれません。
- 18 系の保守更新はバックアップと復元確認後、利用者の書き込みを止め、`caliboo_team_tls build --pull database`、`caliboo_team_tls up -d --wait database` の順に行います。メジャー版更新は別途計画してください。
- 停止は `caliboo_team_tls stop database`、再開は `caliboo_team_tls up -d --wait database` です。初期化済みの `caliboo-team_teamdata` を削除しないでください。初期化が途中で失敗した場合はログと対象ボリュームを確認し、データ保全を優先します。
