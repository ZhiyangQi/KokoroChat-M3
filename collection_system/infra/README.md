# Google Cloud 上の構成と運用

プロジェクト：`YOUR_PROJECT_ID`　リージョン：東京（asia-northeast1）
公開 URL：https://eval-web-PROJECT_NUMBER.asia-northeast1.run.app

## 構成

| 役割 | サービス | ポイント |
|---|---|---|
| Web アプリ | Cloud Run `eval-web` | 使わない間は 0 台まで縮小（費用ほぼ 0）。最大 4 台、1 台あたり同時 40 リクエストまで自動で増減 |
| 評価データ | Firestore（Native mode） | 書き込みはリージョン内で複製保存。7 日間のポイントインタイムリカバリ、日次バックアップ（14 日保持）、削除保護あり |
| 録画 | Cloud Storage `YOUR_MEDIA_BUCKET` | 非公開。ブラウザから署名付き URL で直接アップロード・再生。アップロードから **360 日後に自動削除**（削除後 7 日間は復元可） |
| コンテナ | Artifact Registry `eval` | 最新 5 個を保持 |
| デプロイ | Cloud Build | `infra/deploy.sh`（専用サービスアカウント `eval-web-build` で実行） |
| 構成管理 | Terraform（`infra/terraform`） | 状態ファイルは `gs://YOUR_TFSTATE_BUCKET`（バージョニングあり） |

サービスアカウントは2つで、権限は必要なものだけ：

- `eval-web-run`（アプリ実行用）：Firestore の読み書き、録画バケットの読み書き、署名付き URL の発行
- `eval-web-build`（デプロイ用）：イメージの push、Cloud Run の更新

ログインは ID とパスワードで行い、ログインした ID の役割の画面だけが開きます。URL を知っているだけでは中に入れません。

## オンラインセッション（LiveKit）

- LiveKit Cloud プロジェクト：`wss://YOUR_PROJECT.livekit.cloud`（Terraform の `livekit_url`）
- セッションごとに1つのルーム（ルーム名＝セッションID）。録画はアプリが制御する：だれかが入室・退出するたびに（通話中は20秒ごとにも）ブラウザがサーバーに確認を依頼し、クライエント役とカウンセラーの2人がそろっていれば録画を始め、どちらかがいなくなればすぐ止める。再び2人がそろうと新しいファイルで再開する
- 1人につき1つの MP4（映像 720p と音声）を `gs://YOUR_MEDIA_BUCKET/sessions/<セッション>/live/<開始時刻>_<ID>.mp4` に保存する。同じ時間帯の2人のファイルは開始時刻が同じ。録画ごとに開始・終了時刻を書いたマニフェスト（.json）も保存される
- 録画の開始・停止は操作ログに残る（`rec_start` / `rec_stop` / `rec_error`）
- LiveKit のプランの上限（2026年10月時点）：

  | プラン | 月額 | 同時録画数 | 録画の無料分 | 超過分 |
  |---|---|---|---|---|
  | Build | 無料 | 2 | 60分 | — |
  | Ship | $50 | 100 | 600分 | 映像 $0.02/分 |

  1人の録画で1枠・1分ずつ使うので、50分のセッションは2枠・100分。Build では同時に1セッションまで、月に約30分（2人で）までしか録画できない。本番の収集は Ship が必要
- 鍵は Secret Manager に保存（Terraform の状態ファイルには入らない）：`livekit-api-key`、`livekit-api-secret`、`livekit-egress-key`
- `livekit-egress-key` は録画アップロード専用のサービスアカウント `livekit-egress` の鍵で、`sessions/` の下にファイルを作ることしかできない（読み取り・削除は不可）

鍵の入れ替え：

```bash
printf '%s' 'APIxxxx'   | gcloud secrets versions add livekit-api-key    --data-file=-
printf '%s' 'secret...' | gcloud secrets versions add livekit-api-secret --data-file=-
gcloud run services update eval-web --region asia-northeast1 --update-labels=rotated=$(date +%s)   # 新しい鍵を読み込ませる
```

## 録画の処理ジョブ（`eval-process`）

- Cloud Run ジョブ。Web アプリと同じイメージで `python -m app.worker process-live <セッション>` を実行する（8 vCPU・16 GiB、最長1時間）。Cloud Build がデプロイのたびにイメージを更新する
- イメージは Ubuntu 24.04（ffmpeg 6.1.1、2026-11-28 から）。同日、一部の録画で動画合成が最後に止まらなくなった。原因は動画のデコードのスレッド数（ジョブの8 vCPU では既定で約10）で、合成のデコードを3スレッドに固定して解決（`livemedia.DECODE_THREADS`）。動画合成の時間制限は25分、そのほかの ffmpeg 処理は20分
- 2026-11-30：別の録画でも合成が止まらなくなった（CPU 2個に限っても同じ場所で止まる）。映像と音声を別々の ffmpeg で作り、再エンコードなしで1つにする方法に変更（設定は同じなので結果も同じ。8 CPU で 46〜51分の録画が6〜8分、止まらなかった）。各 ffmpeg の進み具合を監視し、120 秒止まったら作り直す。切り替え順（研究者の指定）：C 従来の1回で作る方法（最速、ただし一部の録画で止まる）→ A 別々・全CPU（2回まで）→ B 別々・CPU 2個 → だめならエラー。使った方法はセッション詳細に表示。1回だけ変えるには、ジョブ実行時の環境変数 `EVAL_COMPOSE_ORDER`（例 `C`）、`EVAL_COMPOSE_CPUS`
- 確認用：`gcloud run jobs execute eval-process --region asia-northeast1 --args=ffcheck,<セッション>,<カウンセラーのずれ秒>,<長さ秒>` でそのセッションの動画を一度だけ合成して、進み具合と所要時間をログに出す（データは書き換えない。最後に `,<飛ばす秒>` を付けると終わりの部分だけ試せる。`EVAL_FF_IN_ARGS` などの環境変数で ffmpeg の設定を試せる）
- Web アプリ（`eval-web-run`）は、このジョブを引数付きで起動する権限（`roles/run.jobsExecutorWithOverrides`）だけを持つ
- 音声認識は OpenAI API（`gpt-transcribe`、約 $0.0045/分）。キーは Secret Manager の `openai-api-key`（ジョブが実行時に読む）
- ログ：コンソールの Cloud Run →「ジョブ」→ eval-process →「ログ」

キーの入れ替え：

```bash
printf '%s' 'sk-...' | gcloud secrets versions add openai-api-key --data-file=-
```

## よく使う操作

```bash
# コードを変更したあとの再デプロイ
bash infra/deploy.sh

# インフラ設定の変更（例：録画の保存日数）: variables.tf を編集してから
cd infra/terraform
terraform init -backend-config="bucket=YOUR_TFSTATE_BUCKET" -backend-config="prefix=eval-web"
terraform plan        # 変更内容を確認してから
terraform apply

# 管理コマンド（Firestore / Cloud Storage に対して実行。gcloud auth application-default login 済みであること）
export EVAL_BACKEND=firestore EVAL_STORAGE=gcs EVAL_BUCKET=YOUR_MEDIA_BUCKET GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
export EVAL_DATA_KEY_SECRET=app-data-key
python -m scripts.admin list                    # アカウント一覧（パスワードの控えが保管済みか）
python -m scripts.admin create-accounts         # 予定のアカウントのうち、まだないものを作成（既存はそのまま）
python -m scripts.admin reset-password R01      # パスワード再発行（研究者自身が忘れたとき）
python -m scripts.admin clear-test-data         # テストのデータ（TEST… と、テスト用アカウント TC/TK のケース・回答・録画・
                                                #   メッセージ・お問い合わせ・シナリオの選択・登録した時間）を確認
python -m scripts.admin clear-test-data --yes   # 上の内容を削除（アカウントと操作ログは残す）。本番の受付の前に実行する
#   ほかの人がテスト中のときは --only TC05,TK05 のように対象を限る（指定しないとテスト用アカウントすべてが対象）
python -m scripts.admin consent-page status      # サイト上での研究参加の同意（on で表示、off で非表示。初期は非表示）
```

## 研究参加の同意の記録

- 参加者がサイト上で署名した同意書は Firestore の `consents` コレクション（ID ごとに1件）に保存される。研究データ（cases / sessions / forms / points など）とは別で、データ出力（ZIP）にも録画のコピー（`backup_media.sh`）にも含まれない
- 研究者は「参加者・ケース」→「同意の記録（CSV）をダウンロード」で一覧（ID・役割・氏名・同意日時・版・ハッシュ・撤回）を取り出し、研究室のサーバに保管する
- 同意したときの文面は `settings/consent_doc_<ハッシュ>` に1版ずつ保存される

## パスワードの控え（`app-data-key`）

- ログインの照合はハッシュだけで行う。研究者が「参加者・ケース」でパスワードを確認できるよう、Secret Manager の `app-data-key` の鍵で暗号化した控えを Firestore に保存している（Web アプリの `eval-web-run` だけが鍵を読める）
- 鍵を入れ替えると、それまでの控えは読めなくなる（ログインには影響しない）。入れ替えた場合は、必要なアカウントのパスワードを再発行する

`scripts.admin wipe --yes-delete-everything` はすべてのデータと録画を削除します。本番のデータ収集が始まったら使わないでください。

## データの保護

- Firestore の削除保護が有効で、`terraform destroy` を実行してもデータベースは削除されない（`deletion_policy = ABANDON`）
- 誤って書き換えたり消したりした場合は、7 日以内なら任意の時点に戻せる（ポイントインタイムリカバリ）。それより前の状態は、日次バックアップ（14 日分）から別のデータベースに復元できる
- 録画は 360 日で自動削除されます（日数は `variables.tf` の `media_retention_days`）。それまでに研究室サーバーへコピーしてください（下記）

## 研究室サーバーへのコピー

`scripts/backup_media.sh` で、Cloud Storage の `sessions/` を丸ごとコピーします。2回目からは新しいファイル・変わったファイルだけを取りに行くので、何度実行してもかまいません。Cloud Storage で 360 日後に消えたファイルも、サーバー側には残ります。

```bash
# 1回目だけ：Google Cloud CLI を入れて、バケットを読めるアカウントでログイン
#   https://cloud.google.com/sdk/docs/install
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# コピー（保存先は任意。テストのセッション TEST…・TC… は除く。含めるときは INCLUDE_TEST=1）
bash scripts/backup_media.sh /data/roleplay

# 毎週月曜 3:00 に自動で実行する例（crontab -e）
# 0 3 * * 1  bash /path/to/eval_web/scripts/backup_media.sh /data/roleplay >> /data/roleplay/cron.log 2>&1
```

保存先の中身（セッションごと）：

| ファイル | 内容 |
|---|---|
| `sessions/<セッション>/live/<開始時刻>_<ID>.mp4` | 1人ずつの録画（映像 720p・音声）。2人がそろっていた区間ごとに1ファイル |
| `sessions/<セッション>/live/<開始時刻>_room.ogg` | ルーム全体の音声（2人の録画の時刻合わせ用） |
| `sessions/<セッション>/live/EG_….json` | 録画ごとの開始・終了時刻 |
| `sessions/<セッション>/video_live.mp4` | ① 用に合成した動画（左：カウンセラー、右：クライエント役） |
| `sessions/<セッション>/transcript_live.json` | ① 用の文字起こし |

- 容量の目安：1人 50 分で約 1.2 GB（720p・約 3 Mbps）。1セッション約 2.5 GB、300 セッションで 700〜800 GB
- ダウンロードには Google Cloud の通信料（インターネットへの転送。アジア向けは 1 GiB あたり 0.12 ドル、2026年10月時点）がかかる。全部で 90〜100 ドル程度の見込み。同じファイルは2回目以降ダウンロードしないので、何度実行しても増えない
- 評価データ（CSV）は、研究者がサイトの「データ出力」から ZIP でダウンロードする
- サーバーで自動実行する場合は、個人のアカウントではなく、このバケットの読み取りだけができる専用のサービスアカウントを作って使うのが安全

## 費用の目安

- Cloud Run・Firestore：この規模なら無料枠の範囲内に収まる見込み
- Cloud Storage：録画の保存と再生の通信量が中心で、収集期間全体で十数ドル程度の見込み
- 予算アラートの設定を推奨：コンソールの「お支払い」→「予算とアラート」
