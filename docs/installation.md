# インストールガイド

## セットアップと起動

以下のコマンドは、リポジトリのルートディレクトリで実行します。

### ローカル環境で動かす

前提となるツールは次のとおりです。

- Python 3.12以降（`venv`を利用できること）
- Node.js 22.4以降とnpm
- Bash（WindowsではWSLを使用）

依存パッケージをインストールし、開発サーバーを起動します。

```bash
bash ./devel/setup.sh --venv
bash ./devel/dev-server.sh
```

セットアップはPythonの仮想環境を`backend/.venv/`に作成し、バックエンドの開発用依存とフロントエンドの依存をインストールします。起動スクリプトは両方の開発サーバーを立ち上げます。停止は`Ctrl+C`です。

Pythonのコマンドを指定する場合は、セットアップ・起動の両方に同じ指定を付けます。

```bash
PYTHON=python3.12 bash ./devel/setup.sh --venv
PYTHON=python3.12 bash ./devel/dev-server.sh
```

> [!TIP]
> Windowsでは、リポジトリをWSLのLinuxファイルシステム上（例: `~/Caliboo`）に置いてください。`/mnt/c`配下では依存のインストールが遅くなったり、ファイル変更の検知が機能しなかったりすることがあります。

### Dev Containerで動かす

DockerとVS Codeの「Dev Containers」拡張機能を用意します。WindowsではWSL上のフォルダを開きます。

1. リポジトリをVS Codeで開きます。
2. コマンドパレットから「Dev Containers: Reopen in Container」を実行します。
3. コンテナ作成時の依存インストールが完了するまで待ちます。
4. コンテナ内のターミナルで次のコマンドを実行します。

```bash
bash ./devel/dev-server.sh
```

依存のインストールを再実行する場合は、コンテナ内で`bash ./devel/setup.sh`を実行してください。

### ブラウザで確認する

| 用途 | URL |
| --- | --- |
| アプリ | <http://localhost:5173/> |
| APIドキュメント（Swagger UI） | <http://localhost:8000/docs> |
| OpenAPI定義 | <http://localhost:8000/openapi.json> |

アプリを開き、次の開発用アカウントでログインします。

| ロール | ログインID | パスワード |
| --- | --- | --- |
| 新入社員 | `yuki` | `caliboo-yuki` |
| 講師 | `sensei` | `caliboo-sensei` |

初回起動時に投入される開発専用のアカウントです。その他のアカウントは[シードデータ](../backend/src/caliboo_api/data/seed/user_seed.py)を参照してください。Dev Containerで画面を開けない場合は、VS Codeの「ポート」タブで`5173`の転送を確認してください。

## データ保存と設定

SQLiteのデータベースは初回起動時に自動作成され、以後の起動でも同じファイルを利用します。別途DBサーバーを起動する必要はありません。

| 環境変数 | 既定値 | 用途 |
| --- | --- | --- |
| `CALIBOO_SQLITE_PATH` | `backend/var/caliboo.db`（リポジトリからの絶対パス） | SQLiteファイルの保存先 |
| `CALIBOO_COOKIE_SECURE` | `false` | `true`または`1`でセッションCookieにSecure属性を付与 |

設定を変える場合は、起動するシェルで環境変数を指定します。通常のローカル開発は既定値のままで動作します。

> [!NOTE]
> 開発時はHTTPで利用するため、`CALIBOO_COOKIE_SECURE`は既定で無効です。また、フロントエンドからの`/api`リクエストはViteがバックエンドへ転送し、Cookie認証に必要な同一オリジンでの通信を保ちます。
詳しいスクリプトのオプション、配布zip、トラブルシュートは[開発用スクリプト](../devel/README.md)を参照してください。
