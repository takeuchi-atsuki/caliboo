# 開発用スクリプトと配布 ZIP

起動時の OS 別コマンドは [インストールガイド](../docs/installation.md)、チーム共有の接続方法と移行は [DB 運用ガイド](../docs/database.md) にまとめています。

## 送る側

Python 3.12 と Git を用意し、レビュー対象の作業ツリーで実行します。配布元は Git で追跡しているファイルの現在の内容です。新しいファイルは先に Git に追加し、未コミットの意図しない変更がないことを確認してください。

| 環境 | 作成コマンド |
| --- | --- |
| Windows PowerShell | `py -3.12 devel/package.py` |
| Windows Git Bash | `bash devel/windows/build-windows.sh` |
| macOS・WSL | `PYTHON=python3.12 bash devel/build.sh` |

出力先は `release/YYYYMMDD_Caliboo.zip` です。ZIP のルートには `Caliboo/` が 1 つあります。[共通処理](package.py) が同梱一覧と各ファイルの SHA-256 を `.caliboo-sources.json` に保存します。全ファイルの検査が終わった後でだけ、同日分の ZIP を置き換えます。圧縮・検証の失敗や必須ファイル不足では非ゼロ終了し、既存の ZIP を保持します。

サーバー管理者だけに配布する場合は同じ環境で `python devel/package.py --server` を実行します。`release/YYYYMMDD_Caliboo-Server.zip` には `Caliboo-Server/` 以下に [管理者用の手順](../deploy/docker/README.server.md)、Dockerfile、Compose 設定、初期化と権限設定のファイル、目録だけが入ります。サーバー側の証明書と鍵は別途用意します。開発者への配布には通常の `Caliboo.zip` を使用してください。

通常の ZIP に同梱するのは README、変更履歴、ドキュメント、アプリとテストのソース、移行履歴、ロック済み依存一覧、Docker・開発環境・CI の設定、配布・検証用スクリプトです。DB・秘密設定・SSH 個人設定・キャッシュ・仮想環境・依存モジュール・過去の通信ログやスクリーンショットは含めません。配布版の Markdown では、省いた証跡へのリンクを旧版の公開リポジトリへのリンクに置き換えます。サンプルの実行に必要な合成入力 2 件は同梱します。

> [!NOTE]
> 同梱ハッシュは破損を検出するためのものです。配布経路の信頼性は別途確認し、受取人には ZIP の SHA-256 を別経路で伝えてください。Windows では `Get-FileHash .\release\対象のZIP名 -Algorithm SHA256`、macOS では `shasum -a 256 release/対象のZIP名` で確認できます。

## 動作確認

Docker Desktop または Linux の Docker Engine と Compose を用意します。仮想環境で以下を実行します。

```bash
python -m pytest --disable-socket devel/test_package.py
python devel/smoke.py
```

`smoke.py` は ZIP を作成して一時フォルダーに展開します。第 1 引数で既存の ZIP を指定することもできます。専用のランダムなプロジェクト名、DB パスワード、空きポートを使います。Chromium で合成日報を提出し、コンテナを破棄・再起動した後の履歴詳細と DB 内の件数を確認します。成功時も失敗時もブラウザーと一時サービスを終了し、一時ボリュームとポートを片付けます。

## 受け取る側

ZIP を展開し、`Caliboo/README.md` から [インストールガイド](../docs/installation.md) に進みます。ZIP はソース配布です。コンテナイメージやパッケージのオフライン配布は含みません。展開先では Git がなくても同梱目録から再梱包できます。新規ファイルを加えた正式なリリースは Git の作業ツリーで作成します。

## 変更を開発する

`setup.sh` はホストで `--venv`、コンテナで `--system` を既定にします。Windows の Git Bash では `windows/setup-windows.sh` が `backend/.venv/Scripts/python.exe` を使用します。macOS と WSL では `backend/.venv/bin/python` です。手動で Python 実行ファイルを指定する場合は、セットアップと起動で同じ `PYTHON` を指定します。

- `caliboo.ps1` と `caliboo.sh` は Docker Compose の起動、停止、整合性確認、テストに使います。
- `dev-server.sh` と `windows/dev-server-windows.sh` は DB の準備を確認して Vite と FastAPI を起動します。片方が終了したときや Ctrl+C で子プロセスも終了します。
- `ci-backend.sh` は一時 DB を作る Linux CI 用です。開発用の DB を停止してから、専用環境で実行します。
- [テスト・ビルドの手順](../docs/development.md) を実行し、変更内容と検証結果を PR に記録します。
