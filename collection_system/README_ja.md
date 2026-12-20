<p align="center"><a href="README.md">English</a> | <b>日本語</b> | <a href="README_zh.md">中文</a></p>

# KokoroChat-M³ データ収集システム

KokoroChat-M³ の収集に使った Web システムです。専門のカウンセラーとクライエント役の参加者が、ビデオ通話でロールプレイによるカウンセリングを行います。システムは各セッションを録画して書き起こし、その後、クライエント役が録画を見返しながら時点ごとの評価を行います。

> 画面は日本語です。すべての機能の詳しい説明は [MANUAL_ja.md](MANUAL_ja.md)、Google Cloud での構成と運用は [infra/README.md](infra/README.md) を参照してください。

<p align="center">
  <img src="assets/data_collection.png" alt="データ収集の流れ" width="900">
</p>
<p align="center"><em>データ収集の流れ</em></p>

## ✨ 機能

- **アカウントと役割**：クライエント役、カウンセラー、運営、研究者が ID とパスワードでログインします。それぞれの役割の画面だけが開きます。
- **電子的な同意**：参加者は研究説明文書と同意書を読み、すべての確認項目にチェックを入れて氏名を入力（電子的な記名）してから、システムを使えるようになります。
- **シナリオの選択**：クライエント役は、演じる人物設定（シナリオ）を1つ選びます。同じシナリオを選べるのは1人だけで、話題ごとに人数の上限があります。
- **日程の調整**：クライエント役が毎週参加できる時間を30分単位で登録し、カウンセラーが担当するクライエント役を選んで、毎週1回・計3回のセッションの日程を決めます。
- **機材チェック**：参加者は、セッションの前にカメラ・マイク・スピーカー・通信速度を確認できます。
- **入室の条件**：セッションの部屋に入る前に毎回、約15秒かけて通信を確かめ、通信が不十分なとき（上り 1.2 Mbps 未満、パケットロス 3% 超、遅延 300 ms 超）、スマートフォン・タブレットのとき、カメラの映像が縦長のときは入室できません。通信の確認は `python -m scripts.admin netgate off` で止められます。
- **ビデオ通話と録画**（[LiveKit](https://livekit.io/)）：2人がそろうと自動で録画を始め、どちらかが退出すると止めます。1人につき1つの MP4 と、2人の声を混ぜた部屋全体の音声を録ります。
- **自動処理**（Cloud Run ジョブ）：
  - 各人の音声を部屋全体の音声と照合して、録画の時刻を合わせる
  - 2人を横に並べた動画を作る
  - Silero VAD で発話区間を検出し、OpenAI の音声認識 API で書き起こす
  - 書き起こしをターンに分け、固定の評価時点を10か所置く
- **時点ごとのクライエント評価**：クライエント役は録画を見返しながら、固定の10時点と、自分で選んだ10か所について評価します。評価するのは、自分の状態（A1〜A3）と、直前のカウンセラーの発言への反応（B1〜B3）で、それぞれ −3〜+3 の7段階です。
- **セッション後のアンケート**：クライエント役用とカウンセラー用があります。質問文は `app/items.py` にあります。
- **前回のふりかえり**：2回目・3回目の前に、それまでのセッションを LLM が要約したものをクライエント役に表示します。
- **データ出力**：研究者は、評価・アンケート・書き起こしのすべてを CSV ファイルにまとめた ZIP をダウンロードできます。

<p align="center">
  <img src="assets/appendix_system.png" alt="システムの主な画面" width="800">
</p>
<p align="center"><em>主な画面：(a) シナリオの選択、(b) 参加できる時間の登録、(c) オンラインセッション、(d) 時点ごとの評価、(e, f) セッション後のアンケート。図中の文字は英語に訳しています（実際の画面は日本語です）。</em></p>

## 🚀 クイックスタート（ローカル）

必要なもの：Python 3.9 以上。録画を処理する場合は ffmpeg も必要です。

```bash
cd collection_system
bash start.sh
```

http://localhost:8000 を開いてください。初回は `start.sh` が仮想環境とデモ用のデータを作ります。デモ用の ID とパスワードは画面に表示され、`data/logins.txt` にも保存されます。`demo/` のデモ録画は合成したもの（色の付いた四角と字幕、架空の対話）で、`python scripts/build_demo_media.py` で作り直せます。

ローカルでは、データを SQLite に、ファイルをディスクに保存します。ビデオ通話を使うには LiveKit の設定が必要です（下記）。

録画を処理するには、先に Silero VAD のモデル（MIT ライセンス）をダウンロードしてください。

```bash
curl -L -o app/data/silero_vad.onnx \
  https://raw.githubusercontent.com/snakers4/silero-vad/v5.1.2/src/silero_vad/data/silero_vad.onnx
```

## ⚙️ 設定

設定はすべて環境変数で行います。一覧は [.env.example](.env.example) を参照してください。主なものは次のとおりです。

| 変数 | 内容 |
|---|---|
| `EVAL_BACKEND` / `EVAL_STORAGE` | `sqlite` / `local`（既定）、Google Cloud では `firestore` / `gcs` |
| `EVAL_BUCKET`、`GOOGLE_CLOUD_PROJECT` | Cloud Storage のバケットとプロジェクト（Google Cloud のみ） |
| `LIVEKIT_URL`、`LIVEKIT_API_KEY`、`LIVEKIT_API_SECRET` | ビデオ通話に使う LiveKit のプロジェクト |
| `LIVEKIT_EGRESS_GCP_KEY` | LiveKit が録画をアップロードするためのサービスアカウントの鍵（書き込み専用） |
| `OPENAI_API_KEY` または `EVAL_OPENAI_SECRET` | 音声認識と前回のふりかえり |
| `EVAL_DATA_KEY` または `EVAL_DATA_KEY_SECRET` | 保存するパスワードの控えを暗号化する鍵 |
| `EVAL_ETHICS_NO` | 同意のページに表示する倫理審査の承認番号（任意） |

評価時点の数、期限、セッションの間隔、収集期間の終了日などの研究の条件は、`app/config.py` で設定します。

## ☁️ Google Cloud へのデプロイ

`infra/terraform` で Cloud Run、Firestore、Cloud Storage、Artifact Registry、Secret Manager を構成し、`infra/deploy.sh` で Cloud Build を使ってアプリをビルド・デプロイします。認証情報は Secret Manager だけに保存します（`livekit-api-key`、`livekit-api-secret`、`livekit-egress-key`、`openai-api-key`、`app-data-key`）。コード、Terraform の状態ファイル、このリポジトリには入りません。詳しくは [infra/README.md](infra/README.md) を参照してください。

## 🔧 ご自身の研究に合わせるには

- **シナリオ**：`app/data/scenarios.json` には、形式を示すための架空の例が2件入っています。シナリオの全体は、データセットと一緒に公開します。
- **同意書の文面**：`app/data/consent.json` はテンプレートです。承認された Word ファイルから `python -m scripts.consent_from_docx 説明文書.docx 同意書.docx --version "..."` で作り直してください。
- **評価項目とアンケート**：`app/items.py`
- **使い方のページ**：参加者向けの使い方で使っている画面の画像（`app/static/guide/*.jpg`）は含めていません。

## 📜 ライセンス

コードは [MIT ライセンス](LICENSE)で公開しています。同梱の LiveKit クライアント SDK（`app/static/vendor/`）は Apache-2.0、別途ダウンロードする Silero VAD のモデルは MIT ライセンスです。

本システムを利用する場合は、KokoroChat-M³ の論文を引用してください（[メインの README](../README_ja.md#citation) を参照）。
