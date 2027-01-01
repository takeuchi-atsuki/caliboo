# データベースの移行と共同開発

## 接続先を分ける

| 用途 | 接続先 | 変更方法 |
| --- | --- | --- |
| 開発者個人の DB | `127.0.0.1:55432/caliboo`、コンテナ内は `db:5432/caliboo` | ローカルの `db` または `start` |
| 単体・統合テスト、合成サンプル | ローカルの `caliboo_test`、ケースごとに別スキーマ | テストが構築・破棄 |
| PR と main の CI | ランナーに作る一時 PostgreSQL 18 | 比較元からの移行、空 DB への適用、再実行、差分検査 |
| チーム共通の記録 | 管理者が用意する専用 PostgreSQL 18 | 保護した GitHub Environment から、合格した main を適用 |

共有サーバーが未設置、または停止中でも、各 PC のローカル開発と PR の検証は継続できます。共有 DB を別の常時稼働サーバーに設置すれば、管理者の PC を停止しても共同作業やマージ後の更新を続けられます。

3〜5 人の開発者は、ブランチごとの変更を個人の DB で試します。チームの同じ日報を使う場合だけ、全員が同じ版のアプリから共有 DB に接続します。ローカル DB 間のレコードの自動同期はありません。PR で共有 DB に接続することもありません。

> [!IMPORTANT]
> 旧 DB の移行はデータ管理者 1 名が行います。各 PC の SQLite で主キーやログイン ID が重複する可能性があります。どのスナップショットを正本とするかチームで決め、別の DB と統合する場合は重複の解決方針を先に決めてください。取込コマンドは既存行を上書きしません。

## SQLite を一度だけ取り込む

対象は移行直前の Caliboo（Git `118a87e4`）と同じ 41 表・列構成の DB です。移行先は空の専用 DB を用意します。過去版の未対応スキーマや未知の表・列がある場合は中断します。旧ファイルを削除しないでください。

1. 旧版の API・ワーカーへの書き込みを停止し、移行先の API も止めます。旧 Docker 版の場合は、停止した旧バックエンドのデータボリュームから SQLite 本体と同じ場所にある WAL 等を一緒に、権限を絞った作業領域に保全します。ZIP や Git の作業ツリーの外に保存してください。
2. Python 3.12 で [スナップショット作成](../devel/snapshot_sqlite.py) を実行します。第 2 引数には存在しない新しいパスを指定します。バックアップ先の親フォルダーは先に作ってください。

```bash
python devel/snapshot_sqlite.py /path/to/old/caliboo.db /path/to/private/snapshot.db
```

3. [ホストでのセットアップ](installation.md) で仮想環境を有効にします。ローカルに取り込む場合は、空の環境で `bash devel/caliboo.sh db` まで実行し、同じローカル用 `PGPASSWORD` を入力します。`start` はまだ実行しません。初回の取り込み先を分けるには [別プロジェクトの例](../deploy/docker/README.md) を使えます。
4. 共有 DB に取り込む場合は、下記の専用 DB と移行用ロールを使います。初回は Actions で空のスキーマまで作れます。行を入れる前に API を開始しないでください。管理者用の専用端末で `CALIBOO_SHARED=true` と所有ロールの `CALIBOO_DATABASE_URL` を設定します。接続情報は非表示入力または組織のシークレット管理を使用してください。
5. アプリを起動する前に次の順で実行します。Windows では有効化した仮想環境の `python` と、アクセス可能なファイルパスを指定します。

```bash
python -m caliboo_api.import_sqlite /path/to/private/snapshot.db
python -m caliboo_api.import_sqlite /path/to/private/snapshot.db --verify
python -m caliboo_api.migrate check
```

6. 表ごとの行数を控え、全表の照合成功を確認します。共有用の所有ロールの接続設定を解除します。共有側では下記の実行ロールに切り替え、取り込んだデモ利用者や既存セッションの扱いを確認してから接続を開放します。デモ投入を無効にしても旧版から引き継いだユーザーは残ります。
7. アプリを起動し、ログイン、日報の履歴と下書き、OJT、課題、強みの承認状態を確認します。照合完了前に新しい書き込みを許可しないでください。

[取込ツール](../backend/src/caliboo_api/import_sqlite.py) は SQLite を読み取り専用で開き、整合性・外部キー・列・真偽値を検査します。PostgreSQL 側で対象表への書き込みをロックし、外部キーの参照順でデータをコピーします。主キー順に全行と JSON の null・SQL NULL を照合し、削除された ID の採番履歴も引き継ぎます。採番調整はロールバック可能な [ALTER SEQUENCE RESTART](https://www.postgresql.org/docs/18/sql-altersequence.html) を使います。`--verify` は取り込み直後に再照合するためのコマンドです。新規書き込み後は同一性が失われます。

### 移行に失敗したとき

- 取込処理中の失敗では、この処理で適用した DDL、履歴、データ、採番調整をまとめて取り消します。以前からある表と行は維持されます。元の SQLite を保全し、接続設定、旧版の構成、外部キーや重複、移行先が空かを確認します。
- 切り替え前なら、移行先を停止したまま旧版と元 DB で再開できます。切り替え後に書き込みが発生した場合はその差分を保全し、別 DB にバックアップを復元して突合します。古いファイルへの単純な切り戻しでは新しい書き込みが失われます。

## 共有 PostgreSQL の準備

DB 管理者が専用の PostgreSQL 18 と接続経路を用意します。安定した DNS 名と検証可能なサーバー証明書が必要です。開発者の PC と移行ランナーからのみ接続を許可し、インターネット全体に DB ポートを開放しません。閉域の場合は組織で承認した接続経路と、必要に応じてデプロイジョブ専用のランナーを用意します。PR のコードは共有 DB に到達できるランナーで動かしません。

### Docker で新しい共有サーバーを構築する

[サーバー管理者用の手順](../deploy/docker/README.server.md) に従います。専用 ZIP は [配布ガイド](../devel/README.md) の `--server` で作れます。初回は外部ポートなしで起動し、専用 DB、移行ロール、権限グループと開発者 5 人分のロールを作成します。接続経路と TLS の用意が済むまでチームのログインは無効です。この手順では次の手動作成 SQL を重ねて実行しないでください。

### 用意済みの PostgreSQL 18 に手動で作成する

以下は専用インスタンスでの初回例です。マネージド DB では同等の設定を管理画面で行えます。DB 管理者が `psql` でロールを作成し、パスワードは対話入力で個別に設定します。既存のロールや DB を再利用する場合は権限と所有者を先に確認してください。

```sql
CREATE ROLE caliboo_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE caliboo_runtime NOLOGIN;
CREATE DATABASE caliboo_shared OWNER caliboo_migrator;
REVOKE ALL ON DATABASE caliboo_shared FROM PUBLIC;
GRANT CONNECT ON DATABASE caliboo_shared TO caliboo_migrator;
\password caliboo_migrator
```

1. `caliboo_migrator` を GitHub Environment にだけ登録し、初回の自動移行を完了させます。SQLite からの初回取込は管理者が必要な場合だけ実施します。
2. `caliboo_shared` に所有者 `caliboo_migrator` で接続し、リポジトリのルートから `psql` の `\i deploy/docker/shared-access.sql` を実行します。[権限設定 SQL](../deploy/docker/shared-access.sql) はスキーマ作成と履歴の更新を実行ロールに許可しません。将来この所有者が作る表・シーケンスには [既定権限](https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html) を設定します。
3. DB 管理者が開発者ごとにロールを作ります。次の例の `developer_a` を置き換えて 3〜5 人分繰り返し、退任時は該当ロールのログインを停止します。各ロールには同じ業務データの読み書き権限があります。機密データには開発者用の匿名化済み環境を用意してください。

```sql
CREATE ROLE developer_a LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE IN ROLE caliboo_runtime;
\password developer_a
```

### 共有 DB への接続 URL

接続 URL の形は `postgresql://USER:PASSWORD@HOST:5432/caliboo_shared?sslmode=verify-full` です。ユーザー名とパスワードの予約文字はパーセントエンコードします。システムのルート証明書を既定で使い、[TLS のホスト名・証明書を検証](https://www.postgresql.org/docs/18/libpq-ssl.html) します。独自 CA では接続するコンテナとランナーに CA 証明書を読み取り専用で提供し、`sslrootcert` にそれぞれの環境の絶対パスを指定します。共有 URL の追加オプションは `sslrootcert`、`connect_timeout`、`application_name` に限ります。

### 開発者の PC から共有 DB を使う

ローカル版を `down` で停止し、チームで指定した同じアプリの版を使います。次のコマンドの入力欄には、自分の実行ロール用 URL を貼り付けてください。URL は画面に表示されず、[Compose secret](https://docs.docker.com/reference/compose-file/secrets/) として API に渡ります。共有版の Compose は DB を起動せず、DDL とデモアカウントの投入も行いません。

| 操作 | Windows PowerShell | macOS・Git Bash |
| --- | --- | --- |
| 接続 | `.\devel\caliboo.ps1 shared-start` | `bash devel/caliboo.sh shared-start` |
| 状態 | `.\devel\caliboo.ps1 shared-status` | `bash devel/caliboo.sh shared-status` |
| 停止 | `.\devel\caliboo.ps1 shared-down` | `bash devel/caliboo.sh shared-down` |

空の DB を使う場合、管理担当者が起動後に 1 回だけ次のコマンドで初期管理者を対話作成し、画面からチームのアカウントを発行します。アプリのログインと DB のロールは別です。

```bash
docker compose --env-file deploy/docker/compose-vars -f deploy/docker/compose.shared.yaml exec backend python -m caliboo_api.manage --login-id admin --display-name 管理者
```

## GitHub Actions の初期設定

標準ホストランナーと `contents: read` を使います。成果物や依存キャッシュを GitHub に保存しません。

### ローカル DB だけで開発する場合

共有用の Environment、Secret、変数の設定は不要です。[ワークフロー](../.github/workflows/ci.yaml) は PR と `main` の push で一時 PostgreSQL 18 を作り、マイグレーション、テストとビルドを検証します。共有 DB のジョブ `Migrate shared PostgreSQL` は既定でスキップされます。各自の DB は最新のコードを取得して `start` または `db` を実行すると更新されます。

`main` を保護する場合は、PR による変更と最新のベースへの追従を求め、共同開発者がそろったらレビュー人数を設定します。必須チェックは `PostgreSQL 18 and Python`、`Frontend`、`Source ZIP (windows-latest)`、`Source ZIP (macos-latest)`、`Clean install and Chromium` の 5 件です。共有 DB のジョブは必須チェックに含めません。

### 後から共有 DB の自動移行を有効にする場合

1. サーバー、接続経路、バックアップと復元手順を確認します。管理者がリポジトリの Settings → Environments に [環境](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) `shared-postgresql` を作り、デプロイ対象を `main` ブランチに制限します。必要に応じて承認者を設定します。
2. その環境の Secret `CALIBOO_MIGRATION_URL` に所有ロール用の TLS 接続 URL を設定します。PR には渡しません。
3. Settings → Secrets and variables → Actions → Variables → New repository variable で [リポジトリ変数](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables) `CALIBOO_SHARED_MIGRATIONS` を `true` にします。ジョブ開始前の判定に使うため、Environment 変数には設定しません。自動移行を有効にした後に Secret が欠けていればエラーになります。
4. Actions → Caliboo → Run workflow で `main` を実行するか、次の `main` へのマージ時に初回の更新を行います。全検査の合格後、先端コミットだけを直列に適用します。`Migrate shared PostgreSQL` の成功を確認してから同じ版の API に切り替えます。各 PC のデータは自動同期されません。自動移行を止めるにはリポジトリ変数を `false` にするか削除します。

### 変更を追加する

ローカルのみで[開発環境](installation.md)を準備し、最新の main からブランチを作ります。共有 URL は解除してください。`backend/` で次を実行します。

```bash
python -m caliboo_api.migrate upgrade
# models.py または extension_models.py を変更してから実行
python -m alembic revision --autogenerate -m "add report field"
python -m alembic heads
python -m caliboo_api.migrate upgrade
python -m caliboo_api.migrate check
```

- 生成された DDL、データ補完、制約、索引、ダウングレード手順をレビューします。公開済み履歴は追記専用です。先端が分かれた場合は main を取り込み、未公開の変更の親と実行順を調整し、先端を 1 つにします。使い捨て DB で最初から再検証します。
- [Alembic の接続共有](https://alembic.sqlalchemy.org/en/latest/cookbook.html) により、DDL とバージョン更新と差分検査は同じトランザクションで動きます。移行内で明示的に commit せず、トランザクション外の DDL を混在させません。ロック取得の待ち時間は 30 秒です。
- モデルと履歴を同じ PR に含めます。既存 API との互換性を保つため、列の追加・データ補完・読み替えを先に実施し、旧列の廃止は全員が切り替えた後の別 PR にします。自動検出が難しいデータ変換には専用テストを追加します。
- CI は旧履歴の改変、比較元からの更新、空 DB への反復適用、モデル差分、テスト、ビルド、監査、ZIP のクリーン起動、TLS と権限を検証します。一時 DB に 5 人分の個別ロールで並行して書き込み、全員が別の接続から同じ 5 件を読めることも検証します。作業者はマージ後に `db` または `start` を実行して自分の DB を更新します。

### バックアップと障害時の復旧

変更の前に管理者がプロバイダーのスナップショットまたは `pg_dump -Fc` でバックアップを取得します。資格情報はパスワードプロンプトや組織の仕組みを使い、出力は配布先の外で保護します。別の空 DB に `pg_restore --exit-on-error` で復元し、件数とアプリの起動を事前に確認してください。

適用失敗時は API の切り替えを止め、直前の `alembic_version` と DB の状態を確認します。接続設定や権限が原因なら修復後に Actions の `Run workflow` で main を再実行します。コードの修正は新しい PR にします。適用済みの履歴を改変せず、必要に応じて復旧用の追加移行または別 DB への復元を選びます。データを失う可能性がある自動ダウングレードは行いません。

## 接続設定の一覧

| 変数 | 用途 |
| --- | --- |
| `CALIBOO_DATABASE_URL` | ホスト開発での接続先上書き。既定は `postgresql+psycopg://caliboo@127.0.0.1:55432/caliboo` |
| `CALIBOO_DATABASE_URL_FILE` | 共有用 Compose が渡す実行ロールの URL ファイル |
| `PGPASSWORD` / `CALIBOO_DB_PASSWORD_FILE` | ローカル用のパスワードまたはコンテナ内の secret |
| `CALIBOO_TEST_DATABASE_URL` | `postgresql+psycopg://caliboo_test@127.0.0.1:55432/caliboo_test` が既定。ホストはループバックまたは Compose の `db` に限定し、クエリ指定は不可 |
| `CALIBOO_SHARED` | `true` では URL と TLS 検証が必須。デモ投入は無効 |
| `CALIBOO_DEMO_SEED` | 通常のローカル起動は `true`。接続先の明示時は既定で無効。変更しても既存ユーザーは削除されない |
| `CALIBOO_COOKIE_SECURE` | ローカル HTTP では `false`。HTTPS 配下で運用するときは `true` |

ポートを変更してホスト開発を行う場合は、両方の URL の `55432` を同じポートに変更します。接続先を明示したホストの起動スクリプトは整合性検査のみを実行するため、先に `db` で移行してください。
