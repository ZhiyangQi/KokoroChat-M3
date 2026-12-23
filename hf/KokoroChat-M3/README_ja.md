
<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

[English](README.md) | **日本語** | [中文](README_zh.md)

</div>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Audio & Video](https://img.shields.io/badge/HuggingFace🤗-Audio%20%26%20Video-66ccff)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³

**マルチモーダル・複数セッションの日本語ロールプレイ心理カウンセリング対話データセット（時点ごとのクライエント評価付き）**

## 🌟 概要

KokoroChat-M³ は、オンラインのビデオ通話で行った日本語の心理カウンセリングのデータセットです。各セッションでは、資格をもつカウンセラーが、シナリオシートに書かれたクライエントを演じるロールプレイヤーと話しています。同じカウンセラーとクライエントが約1週間おきに3回のセッションを行うので、1つのケースで、一人のクライエントの悩みをセッションをまたいで追うことができます。各セッションの後、クライエントは録画を見返しながら、約 20 の時点で、自分の気持ちと、カウンセラーの言葉をどう受け取ったかを評価しています。

<p align="center">
  <img src="assets/teaser.png" alt="KokoroChat-M³ の1つのケース：3回のセッションと、それぞれの映像・音声、書き起こし、時点ごとのクライエント評価" width="560">
</p>
<p align="center"><sub><b>1つのケースの3回のセッション</b>（例）。各セッションには、二人の映像と音声、時刻つきの書き起こし、20 の時点でのクライエントの評価があります。ヒートマップの上の3行はクライエント自身の状態、下の3行はカウンセラーの発言への反応です。</sub></p>

**特徴**

- **プロのカウンセラーと、ロールプレイのクライエント**：資格をもつカウンセラー 16 名（経験 6〜26 年、平均 11.8 年）と、ロールプレイヤー 45 名。シナリオは [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) の対話から作成し、専門家が確認しています。ロールプレイヤーに台本はありません。
- **複数セッション**：1ケースにつき約1週間おきに3回。セッションの間には、クライエントの生活に新しい出来事が起きます。2回目・3回目の前に、クライエントは LLM が書いた前回の要約を読み、カウンセラーは自分の記録を読み返しました。
- **マルチモーダル**：映像・音声と、すべての発話に時刻がついた日本語の書き起こし（逐語版とケバ取り版）。7言語への機械翻訳もあります。
- **時点ごとのクライエント評価**：各セッションについて、クライエントが等間隔の 10 時点と自分で選んだ 10 時点を 6 項目（−3〜+3）で評価し、二人ともアンケートに回答しました。

## 📦 本リポジトリの内容

| ファイル | 1行の単位 | 内容 |
|---|---|---|
| `data/dialogues.jsonl` | セッション | カウンセラーとクライエントの時刻つきの書き起こし（逐語版 `text` とケバ取り版 `text_clean`） |
| `data/translations/<lang>.jsonl` | セッション | `text_clean` の `en`・`zh`・`ko`・`es`・`fr`・`de`・`hi` への機械翻訳 |
| `data/moment_ratings.jsonl` | 評価 | 各セッション約 20 の時点でのクライエントの評価 |
| `data/client_questionnaire.jsonl` | セッション | クライエントのセッション後アンケート |
| `data/counselor_questionnaire.jsonl` | セッション | カウンセラーのセッション後アンケートとセッション記録 |
| `data/recaps.jsonl` | ふりかえり | 次のセッションの前にクライエントが読んだ、前回のセッションの要約 |
| `data/scenarios.jsonl` | シナリオ | クライエントに渡したロールプレイのシナリオシート |
| `data/scenario_common_rules.txt` | – | 全シナリオ共通のルールと事前準備 |
| `data/participants.jsonl` | 参加者 | 性別・年齢層、カウンセラーの経験年数と資格 |
| `data/folds.json` | – | 論文で用いたカウンセラー単位の交差検証の分割（3 分割）。「評価」を参照 |

映像・音声は別のリポジトリ [KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) にあり、申請制です。

ファイル間は `session_id`（例：`C01-S1` ＝ ケース C01 の1回目）、`utterance_id`、`scenario_id`、`client_id`、`counselor_id` で対応します。翻訳以外のテキストはすべて日本語です。`session_id` を持つファイルには、すべて `counselor_id` もあります。クライエント ID は `session_id` のハイフンより前の部分です。

```python
from datasets import load_dataset

dialogues = load_dataset("ZhiyangQi/KokoroChat-M3", "dialogues", split="train")
ratings = load_dataset("ZhiyangQi/KokoroChat-M3", "moment_ratings", split="train")
english = load_dataset("ZhiyangQi/KokoroChat-M3", "translations_en", split="train")
```

## 📊 統計

全 135 セッションの数値です。

| | |
|---|---|
| 参加者 | クライエント役 45 人、カウンセラー 16 人 |
| ケース（クライエント1人とカウンセラー1人の組） | 45 |
| セッション | 135（1回目 45、2回目 45、3回目 45） |
| 合計時間 | 106.1 時間 |
| 1セッションの長さ | 平均 47.2 分（29.7〜57.0 分） |
| 発話 | 合計 59,570、1セッション平均 441 |
| 時点ごとの評価 | 2,700、1セッションあたり約 20 |

## 🔄 データの収集方法

<p align="center">
  <img src="assets/data_collection.png" alt="データ収集の流れ：シナリオの作成、参加者とマッチング、複数セッションのロールプレイ、セッション後の評価" width="900">
</p>

1. **シナリオ**：KokoroChat の 6,589 対話から絞り込み、LLM で 309 件のシナリオシートを作成しました。ロールプレイヤーが選んだ 45 件は、専門家が確認しています。
2. **参加者とマッチング**：ロールプレイヤーがシナリオを1つ選び、カウンセラーが日程に合わせて担当します。3回とも同じ組み合わせです。
3. **複数セッションのロールプレイ**：各セッションは 40〜50 分のビデオ通話で、録画し、話者ごとに書き起こしました。
4. **評価**：各セッションの後、クライエントは録画を見返して時点ごとに評価し、二人ともアンケートに回答しました。

収集に使った Web システムは [`collection_system/`](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/collection_system) で公開しています。

## 🗂️ データの項目

### `dialogues.jsonl`

| フィールド | 説明 |
|---|---|
| `session_id` | セッション ID（例：`C01-S1`） |
| `case_id` | 同じクライエント・カウンセラー・シナリオによる一連のセッション |
| `session_no` | 1、2、3 のいずれか |
| `client_id`, `counselor_id` | 参加者 ID（`participants.jsonl` を参照） |
| `scenario_id` | クライエントが演じたシナリオ（`scenarios.jsonl` を参照） |
| `duration_sec` | 録画の長さ |
| `utterances[].id` | セッション内の発話 ID |
| `utterances[].speaker` | `counselor` または `client` |
| `utterances[].start`, `.end` | 録画開始からの時刻（秒） |
| `utterances[].is_backchannel` | 相手の発話中に入った短い相づち（うん、はい など）なら `true`。相手のターンを区切らない |
| `utterances[].text` | 逐語版の書き起こし |
| `utterances[].text_clean` | ケバ取り版（フィラー・相づち・言いよどみを削除し、音声認識の誤りを直したもの） |
| `utterances[].clean_fixes` | `text_clean` で直した箇所（`{"from", "to"}` のリスト） |

**書き起こしの2つの版。** `text` はフィラーや相づちを含む逐語版です。`text_clean`（ケバ取り版）は、すべての発話と ID をそのまま残し、フィラー（えっと、あの、まあ など）、相づちの語（うん、ええ など）、言いよどみ（言いかけてやめた語、すぐに繰り返した語）を削除したうえで、音声認識の誤り（聞き間違い、漢字の変換の誤り、助詞の誤りなど）を文脈に合わせて直しています。直した箇所はすべて `clean_fixes` に記録しています。相手に応じて発話の冒頭で言う「そうですね」は1つ残し、発話の途中に挟まれたものは削除しています。相づちだけの発話は空文字列ですが、相手の 20 字以上の発話が終わった後に（重ならずに）返したものは、1語だけ残しています（例：うんうんうん → うん）。GPT-6.2 Sol（OpenAI Batch API、reasoning effort medium）で作成し、自動で検証しました（記録した修正を元に戻し、句読点を除くと逐語版の部分列になっていること、名前のタグがすべて残っていること）。検証に通らなかった発話は前後の文脈をつけて1回だけ作り直し、それでも通らなかった 30 発話（0.1%）は逐語版のままです。相づち以外の発話では、全体で文字数（句読点を除く）の 16.4% を削除し、3,300 箇所を修正しました。プロンプトは [GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts) にあります。

### `translations/<lang>.jsonl`

ケバ取り版（`text_clean`）の機械翻訳で、言語ごとに1ファイルです：`en`（英語）、`zh`（中国語・簡体字）、`ko`（韓国語）、`es`（スペイン語）、`fr`（フランス語）、`de`（ドイツ語）、`hi`（ヒンディー語）。135 セッションすべてを翻訳しています。

| 項目 | 説明 |
|---|---|
| `session_id` | セッション ID |
| `counselor_id` | カウンセラー ID |
| `language` | 言語コード |
| `utterances[].id` | 発話 ID（`dialogues.jsonl` と同じ） |
| `utterances[].text` | その発話の `text_clean` の翻訳 |

翻訳したのは、相づちではなく、`text_clean` が空でない発話です。セッション全体をまとめて翻訳し、カウンセラーとクライエントの性別も与えています（GPT-6.2 Sol、OpenAI Batch API、reasoning effort low）。名前のタグはそのまま残していますが、カウンセラーがクライエントを名前で呼んでいる箇所（`[NAME_n]さん`）は、それぞれの言語で自然なように「あなた」にあたる語で訳していることがあります。逆に、原文が「あなた」や主語なしの箇所で、クライエントの名前のタグを使っている訳もあります（主に韓国語）。中国語・韓国語・ヒンディー語の訳でペットの名前が日本語の文字のまま残っていた箇所、紛れ込んだかな1文字、ヒンディー語の訳に残っていた数語の日本語は、手で直しました。プロンプトと言語ごとの指示は [GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts) にあります。

### `moment_ratings.jsonl`

各セッションの後、クライエントは録画を見返しながら、約 20 の時点を評価しました。システムがほぼ等間隔に選んだ 10 時点（`fixed`）と、クライエントが自分で選んだ最大 10 時点（`self_selected`）です。各時点は、カウンセラーの発話の終わりです。

| フィールド | 説明 |
|---|---|
| `session_id`, `utterance_id` | その時点の直前のカウンセラーの発話 |
| `counselor_id` | カウンセラー ID |
| `time_sec` | 時点の時刻（その発話の終わり） |
| `type` | `fixed` または `self_selected` |
| `a1`–`a3` | その時点でのクライエント自身の状態（−3〜+3） |
| `b1`–`b3` | そのカウンセラーの発話に対するクライエントの反応（−3〜+3） |
| `reasons` | その時点を選んだ理由（`self_selected` のみ、複数可） |
| `reason_other`, `comment` | 自由記述（任意） |

| 項目 | −3 | +3 |
|---|---|---|
| `a1` 気持ちの状態 | つらい・苦しい | 楽・落ち着いている |
| `a2` 緊張の程度 | 緊張・身構えている | リラックスしている |
| `a3` 話す意欲 | 話すのをためらう | もっと話したい |
| `b1` 言葉の的確さ | ずれていた | 自分の気持ちに合っていた |
| `b2` 気持ちへの影響 | 気持ちが重くなった | 気持ちが軽くなった |
| `b3` 応答のしやすさ | 答えにくかった | 答えやすかった |

`reasons`：`understood`（わかってもらえたと感じた）、`helpful`（役に立った・気づきがあった）、`relieved`（気持ちが楽になった）、`hurt`（気持ちがつらくなった）、`misunderstood`（わかってもらえていないと感じた）、`awkward`（話しにくくなった・違和感があった）、`other`（その他）。

### `client_questionnaire.jsonl`

1行が1セッションで、`session_id` と `counselor_id` があります。尺度：0 全くない、1 ほとんどない、2 少し、3 ある程度、4 かなり、5 非常に。一部のセッションでだけ尋ねた項目は、それ以外のセッションで `null` です。

| 項目 | 内容 |
|---|---|
| `q1` | 聴いてもらえた、わかってもらえたと感じた |
| `q2` | 尊重されたと感じた |
| `q3` | 新しい気づきや体験があった |
| `q4` | 希望や期待を感じられた |
| `q5` | 取り組みたかったことを扱えた |
| `q6` | 一緒に考えながら取り組めた |
| `q7` | やりとりのリズムがあっていた |
| `q8` | 居心地のよいやりとりだった |
| `q9` | 全体として適切でよかった |
| `q10` | 今回の相談は価値があった |
| `q11` | 今後もこのカウンセラーに相談したい |
| `q12` | 前回話したことを踏まえて話してもらえたと感じた（2・3回目） |
| `q13` | 役になりきって話すことができた |
| `q14` | カウンセラーの表情で、話しやすくなった |
| `q15` | カウンセラーの声のトーンが心地よかった |
| `q16` | うなずきや相づちから、話についてきてくれていると感じた |
| `q17` | 沈黙や間（ま）があっても、急かされずに話せた |
| `impression` | 印象に残ったこと（自由記述・任意） |

### `counselor_questionnaire.jsonl`

1行が1セッションで、`session_id` と `counselor_id` があります。`a1`–`a5`：クライエントの評価の推測（尺度は同じ 0〜5）。`c1`–`c5`：セッション記録（自由記述）。`d1`–`d3`：ロールプレイの質。

| 項目 | 内容 |
|---|---|
| `a1` | クライエントは、聴いてもらえた・わかってもらえたと感じていた（`q1` に対応） |
| `a2` | クライエントに新しい気づきや体験があった（`q3` に対応） |
| `a3` | クライエントは、一緒に考えながら取り組めたと感じていた（`q6` に対応） |
| `a4` | クライエントにとって、今回の相談は価値があった（`q10` に対応） |
| `a5` | クライエントは、今後もこのカウンセラーに相談したいと思っている（`q11` に対応） |
| `c1` | 今回新たにわかった重要なこと |
| `c2` | クライエントの主訴・目標についての現時点での理解 |
| `c3` | 前回の未解決事項のうち、今回扱えた・解決したこと（2・3回目） |
| `c4` | 未解決の事項 |
| `c5` | 次回確認したいこと・扱いたいこと（1・2回目） |
| `d1` | クライエント役の話し方は自然で、実際の相談に近かった（0〜5） |
| `d2` | クライエント役の設定や状態は、前回から一貫していた（0〜5、2・3回目） |
| `d3` | 不自然だった点（自由記述・任意） |

### `scenarios.jsonl`

各クライエントは、すべてのセッションで同じシナリオを演じました。シナリオは [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) の対話をもとに LLM で作成しました。`kokorochat_source` は元にした KokoroChat の対話です。

| フィールド | 説明 |
|---|---|
| `scenario_id`, `title`, `intro` | ID・タイトル・一行紹介 |
| `age`, `age_band`, `occupation` | 役の年代・年齢層・職業 |
| `gender`, `gender_label`, `gender_flexible` | 元の KokoroChat のクライエントの性別、参加者に示した性別、別の性別でも演じられるか |
| `topic`, `topic_sub` | 話題（KokoroChat の分類）と細分話題 |
| `sheet` | シナリオシート：`profile`（人物）、`reason`（相談の理由）、`history`（経緯）、`feelings`（気持ち）、`session2`・`session3`（前回からの出来事と話すこと）、`prep`（初回までに考えておくこと） |
| `kokorochat_source` | 元の KokoroChat の対話 |

### `participants.jsonl`

`participant_id`（`K…` カウンセラー、`C…` クライエント）、`role`、自己申告の `gender`（性別）と `age_band`（年齢層）。カウンセラーには `experience_years`（カウンセリングの経験年数）と `qualifications`（資格）もあります（クライエントは `null`）。

### `recaps.jsonl`

2回目と3回目のセッションの前に、クライエントは「前回のふりかえり」を読みました。LLM（GPT-6.2 Sol）が前回のセッションを、演じている人物に向けて要約したもので、実際に話された内容だけを「前回あなたが話したこと（状況・出来事）」「前回話した気持ち」「カウンセラーと話し合ったこと・決めたこと」「次回に持ち越した話題」の4つの見出しで書いています。要約は編集せずに表示し、画面には AI が作成したものであり参考として読むよう書いていました。要約の下には、全員に同じ3つの問い（システム上では回答しない）を示しました：「前回の相談から約1週間、人物の状況や気持ちに変化はありましたか」「前回の相談のあと、人物はどんなことを感じたり考えたりしていましたか」「今回、人物がいちばん話したいことは何ですか」。カウンセラーはこの要約を見ておらず、セッションの前には自分が書いた前回までの記録（`counselor_questionnaire.jsonl` の `c1`–`c5`）が表示されました。

| フィールド | 説明 |
|---|---|
| `session_id` | 要約したセッション |
| `counselor_id` | カウンセラー ID |
| `shown_before` | 要約を表示したセッション |
| `model` | 要約を書いたモデル |
| `text` | 要約 |

## 📏 評価

論文のベンチマークタスクは、`moment_ratings.jsonl` の各時点におけるクライエントの 6 項目の評価（`a1`–`a3`、`b1`–`b3`、−3〜+3）を予測することです。

**データの分割**：`data/folds.json` に、論文で用いたカウンセラー単位の 3 分割交差検証を示します（各分割にカウンセラー 5–6 名、クライエント 15 名、45 セッション）。同じカウンセラーのセッションはすべて同じ分割に入り、各クライエントの担当カウンセラーは 1 名なので、テストセッションのクライエントとカウンセラーは学習データに現れません。分割 *k* をテストするときは残りの 2 分割で学習し、早期終了やモデル選択には分割 (*k* + 1) mod 3 の `dev_counselor` のセッションを学習から除いて用います。

**評価指標**：
- **セッション内 Spearman 相関 ρ<sub>w</sub>**（主指標）：各セッションの各項目について、20 時点での予測と実際の評価の Spearman 相関を求め、6 項目で平均したうえでセッション間で平均します。クライエントがどの時点でより良く、どの時点でより悪く感じたかをモデルが区別できるかを測ります。あるセッション内で予測が一定の場合は ρ = 0 とし、実際の評価が一定の「セッション–項目」の組は除きます。
- **トレンド除去後の ρ<sub>w</sub>**：A 項目の評価はセッションが進むにつれて上がる傾向があり、この傾向に沿って予測するだけで正の ρ<sub>w</sub> が得られます。そこで各セッション内で、予測と実際の評価の両方から時間（`time_sec`）に対する線形トレンドを除いてから ρ<sub>w</sub> を計算します。
- **MAE**：元の尺度での平均絶対誤差です。各クライエントの全体的な水準を正しく推定できているかも反映します。

[`evaluation/evaluate.py`](https://github.com/ZhiyangQi/KokoroChat-M3/blob/main/evaluation/evaluate.py) は予測ファイルからこれらの指標を計算し、交差検証による 2 つのベースラインも作成します（Python の numpy と scipy が必要で、ベースラインには scikit-learn も必要です）。予測のない時点は 0 として扱います。`--compare` は論文と同じく、セッション単位の対応のある Wilcoxon 符号順位検定を行います。

```bash
python evaluate.py --data data --pred predictions.jsonl   # 1 行に 1 時点：session_id, utterance_id, a1 … b3
python evaluate.py --data data --baseline position --out position.jsonl
```

| ベースライン（全 135 セッション） | ρ<sub>w</sub> | トレンド除去後の ρ<sub>w</sub> | MAE |
|---|---|---|---|
| 学習分割の平均値 | .000 | .000 | 1.149 |
| 位置（セッション内の相対時間、リッジ回帰） | .204 | .000 | 1.141 |

## 🔒 匿名化

ロールプレイという性質と、カウンセリングのプライバシーへの配慮から、参加者には実名を使わないよう依頼し、クライエント役には自分自身の悩みではなく、シナリオの悩みについて話してもらいました（自身の実際の出来事や実在の人名も話さないよう依頼しています。`scenario_common_rules.txt` を参照）。それでも、テキストは次のように匿名化しています。

- 人名は `[NAME_1]`、`[NAME_2]` … に置き換えています。参加者の実名、ロールプレイでクライエントが使った名前、話に出てくる人物が対象です。同じケースの中では、どのファイルでも同じ人に同じ番号を付けています。
- 地名は残しています。人を指さない名前（ペット、キャラクター、作品など）も残しています。
- アンケートと評価の自由記述、前回のふりかえりも同じ方法で匿名化しています。
- 参加者の情報は性別と年齢層（カウンセラーは経験年数と資格も）だけで、日付は含めていません。
- 翻訳は匿名化したテキストから作成しており、同じタグを含みます。

## 📥 データの入手方法

| 対象 | 場所 | 入手方法 |
|---|---|---|
| 書き起こし（逐語版・ケバ取り版）と翻訳、時点ごとの評価、アンケート、前回のふりかえり、シナリオ、参加者の属性 | 本リポジトリ | 自由に利用可 |
| 映像・音声 | [ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | 申請制 |

コードと最新情報：[GitHub](https://github.com/ZhiyangQi/KokoroChat-M3)

## 💬 ご質問

ご質問のある方は、このリポジトリの [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions) タブまたは GitHub の [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) に投稿いただくか、第一著者の [Zhiyang Qi](https://zhiyangqi.github.io/) までお気軽にご連絡ください。

<a id="citation"></a>

## 📝 引用

本データセットを利用する場合は、本論文と、ロールプレイのシナリオの元になった KokoroChat を引用してください。

```bibtex
@article{qi2026kokorochatm3,
  title   = {{KokoroChat-M$^3$}: A Multimodal, Multi-Session {J}apanese Role-Playing Counseling Dataset with Moment-Level Client Feedback},
  author  = {Qi, Zhiyang and Toriumi, Fujio and Inaba, Michimasa},
  journal = {arXiv preprint arXiv:2612.37320},
  year    = {2026},
  url     = {https://arxiv.org/abs/2612.37320}
}

@inproceedings{qi-etal-2025-kokorochat,
    title = "{K}okoro{C}hat: A {J}apanese Psychological Counseling Dialogue Dataset Collected via Role-Playing by Trained Counselors",
    author = "Qi, Zhiyang and Kaneko, Takumasa and Takamizo, Keiko and Ukiyo, Mariko and Inaba, Michimasa",
    booktitle = "Proceedings of the 63rd Annual Meeting of the {A}ssociation for {C}omputational {L}inguistics (Volume 1: Long Papers)",
    month = jul,
    year = "2025",
    address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.acl-long.608/",
    doi = "10.18653/v1/2025.acl-long.608",
    pages = "12424--12443"
}
```
