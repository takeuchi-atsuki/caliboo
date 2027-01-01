# ローカルLLMによる強み解析

## 1. 要件を整理する

| 観点 | Calibooで必要なこと |
| --- | --- |
| 今回の入力 | 提出済みの日本語KPT日報、課題の回答、講師の所見を区別する。Keepの自己申告と提出物を根拠にできる。Problem・Try・感情・進捗は背景情報として扱う。 |
| 将来の入力 | 作業ログ、SQL、各種言語のソースコード、実行結果を材料に加える。誰が何を行ったかをたどれるよう、原文・出典・作成者・時点を保持する。 |
| 判定と出力 | 技術面では検証・実装・データ分析、職場のマナーでは報告・相談・相手への配慮など、記録された行動を読む。既存のSFIAスキルコードで候補を分類し、理由、出典IDと原文引用、観測の限界、次の実践を日本語で返す。仕事の進め方の傾向には異なる本人記録が2件以上必要。 |
| 稼働・合格条件 | ホストメモリ割当8 GB、RTX 3060 Ti（VRAM 8 GB）、同時推論1件。サンプル日報を実際に提出し、引用が原文に一致する候補が講師の確認待ちに入り、承認前の本人に候補本文が表示されなければ合格。 |

入力の範囲と根拠の扱いは既存の仕様に合わせる。[解析材料](strength-analysis-input.md)・[強みと仕事の傾向](strength-profile.md)

長い日報・作業ログを複数回に分けて解析する方式と、その処理時間・電力費の試算は[コンテキスト自動切り替えの要件](context-switch-requirements.md)を参照。

## 2. モデルを比較して選ぶ

| 4ビット量子化モデル（Q4_K_M） | 配布容量 | コード生成¹ | 指示追従² | 多言語の知識・推論³ |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-4B-Instruct-2507 | 2.5 GB | 35.1 | 83.4 | 61.6 |
| **Qwen3.5-4B（採用）** | **3.3 GB** | **55.8** | **89.8** | **71.5** |
| Qwen3.5-9B | 6.6 GB | 65.6 | 91.5 | 76.3 |

**Qwen3.5-4Bを採用する。** 旧世代の4Bからコード生成と指示追従の公表値が改善し、9Bよりも入力文脈や推論に使うVRAMを確保しやすい。¹ LiveCodeBench v6、² IFEval、³ MMLU-ProXはいずれも開発元の評価で、量子化・生成条件の異なる本環境での精度は別途評価する。日本語の職場マナー判定は今回のサンプルの対象外。[Qwen3の評価](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507#performance)・[Qwen3.5の評価](https://huggingface.co/Qwen/Qwen3.5-4B#benchmark-results)

配布容量はOllamaのタグに表示されるダウンロードサイズ。実行時のメモリは次節に記載する。[Qwen3 4B](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M)・[Qwen3.5 4B](https://ollama.com/library/qwen3.5:4b-q4_K_M)・[Qwen3.5 9B](https://ollama.com/library/qwen3.5:9b-q4_K_M)

入力の事前計数にはQwen3.5-4B公式の `tokenizer.json` をgzip圧縮して同梱した（Apache 2.0、元ファイルのSHA-256は `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42`）。実行時はローカルファイルを読む。Ollamaと同様に原文をUnicode正規化せず計数し、日本語・SQL・Python・絵文字・分解表記の濁点の5例で実入力数と一致することを確認した。[公式配布元の固定版](https://huggingface.co/Qwen/Qwen3.5-4B/tree/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a)・[同梱ライセンス](../backend/src/caliboo_api/tokenizer_assets/Qwen-LICENSE.txt)

## 3. 基盤を起動し、サンプル日報を解析する

日報画面と同じ提出APIから、3Dモデル、SQLite演習、PythonでのAPI確認を記録したサンプルを一時DBに登録する。この日報はAIが作業を代行したPoCであり、評価対象は記録にあるAIの作業に限る。[サンプル日報](../devel/poc_takeuchi/trace/report_payload.json)・[再現スクリプト](../devel/local_strength_sample.py)

### 実機での解析結果（2026-12-01）

| 確認項目 | 結果 |
| --- | --- |
| 日報提出から保存まで | **8.5秒、1試行で完了**。モデルをアンロードした状態から再読込。モデルの取得と初回ウォームアップは事前に完了。 |
| 強み候補 | **メッシュの検証と修正**（検証スキル `TEST`）1件。講師確認待ちで保存し、提出者の画面用APIでは候補本文が非公開であることを確認。 |
| 根拠 | Keep欄の引用3件が原文と一致。例「3,634頂点・7,216三角形について、生成時と再読込時にメッシュを検証した。」 |
| ホストメモリ | Windows 11でOllamaと子プロセスのコミット量を合計8.00 GBに制限。サーバー起動から検証終了までのピークは**6.69 GB**。 |
| GPU | RTX 3060 Ti。全33層をGPUに配置。Ollama報告のモデルVRAMは3.36 GB。完了直後のGPU全体は5,142 / 8,192 MiB（ほかのアプリを含む）。 |

初回の試作では、モデルが「8/8 項目」のように空白を挿入して引用検証に失敗した。最終版では、モデルが根拠の文を番号で選び、Calibooが元の日報からその文を取り出す。使用モデルのダイジェストは `d8b0f5e9760c`（先頭12桁）、保存されたプロンプト版は `local-strength-2026-12-01.1`。

### 長文の自動切り替え（2026-12-01）

一時DBに同じPoCの3課題を別々の日報として提出し、3D生成コード・SQLと実行結果・Pythonテストを各Keep欄に添えた。短文は提出から、長文は3件を登録した後のワーカー起動から、講師確認待ちを確認するまでを測った。

| 入力 | 抽出＋中間統合＋最終判定 | 最大入力／回 | 所要時間 | 講師確認待ち |
| --- | --- | ---: | ---: | --- |
| 元の短い日報1件 | 0＋0＋1＝1回 | 1,790トークン | 5.4秒 | 1候補、引用3件 |
| 日報3件に成果物を添付 | 6＋2＋1＝9回 | 5,878トークン | 20.0秒 | 2候補、引用6件 |

長文では「Pythonスクリプト開発」と「3D データ構造の検証と解析」が候補になった。6件の引用はすべて出典の原文と一致した。全候補に「AIが代替した作業の記録に限る。」と明記され、承認前の本人向けAPIに候補本文は出なかった。同じ長文を再実行し、Windowsジョブの現在コミット量を50ミリ秒間隔で測定したところ、Ollamaと子プロセスの合計は最大6.81 GBだった（設定上限8 GB）。

回帰テストはバックエンド単体674件・統合78件、フロントエンド335件が通過した。中断・再試行時の再開、重複保存の防止、独立した本人記録2件を必要とする仕事の傾向は[自動テストの対応表](test-perspectives.md)に記載している。職場マナーや各言語での判定精度は講師評価の対象とする。

<details>
<summary>Windowsでの起動・再実行手順（PowerShell）</summary>

同じWindows x64ホストのリポジトリ直下で実行する。Python 3.12以降とOllama 0.40.19を使用する。新規セットアップ時、Ollamaの常駐アプリがポート11434を使用中ならタスクトレイから終了する。[Windows版の導入](https://docs.ollama.com/windows)・[検証したリリース](https://github.com/ollama/ollama/releases/tag/v0.40.19)

端末1で依存を導入し、推論サーバーを起動する。[ランチャー](../devel/windows/serve_local_llm.py)はOllamaと子プロセスの合計コミット量を8 GBに制限し、同時にロードするモデル・推論要求を各1件にする。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e "./backend[dev,local-windows]"
.\.venv\Scripts\python devel/windows/serve_local_llm.py
```

検証機ではポータブル版を導入済み。PATHにOllamaがない場合、この機械では次のコマンドで起動できる。

```powershell
.\.venv\Scripts\python devel/windows/serve_local_llm.py --ollama "$env:LOCALAPPDATA\Programs\Caliboo-Ollama\0.40.19\ollama.exe"
```

端末2でモデルを取得し、[ローカルのテスト専用 PostgreSQL](installation.md) に用意した一時スキーマにサンプル日報を1件提出する。検証機ではモデルも取得済みなので、Pythonの2コマンドで短文と長文を再検証できる。

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/pull -Method Post -ContentType application/json -Body '{"model":"qwen3.5:4b-q4_K_M","stream":false}' -TimeoutSec 1800
.\.venv\Scripts\python devel/local_strength_sample.py
.\.venv\Scripts\python devel/local_strength_sample.py --long
```

通常のアプリでは次の設定でバックエンドを起動して、日報画面から提出する。文脈は8,192トークン、出力上限は2,048トークン。指示・資料・スキーマを合わせた入力が5,888トークンを超えると、記録ごとの根拠の抽出と統合に切り替わる。1ジョブの材料と進捗は合計200,000 UTF-8バイトまで。

```powershell
$env:CALIBOO_AI_PROVIDER = "ollama"
.\.venv\Scripts\python -m uvicorn caliboo_api.main:app --host 127.0.0.1 --port 8000
```

</details>
