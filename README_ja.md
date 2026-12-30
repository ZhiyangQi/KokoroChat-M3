<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<p align="center"><a href="README.md">English</a> | <b>日本語</b> | <a href="README_zh.md">中文</a></p>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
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

## 📦 データの内容

| データ | 内容 | 規模 |
|---|---|---|
| 書き起こし | カウンセラーとクライエントの時刻つきの発話。逐語版と、ケバ取り版（GPT-6.2 Sol によるフィラーの削除と音声認識の誤りの修正） | 135 セッション（1回目 45、2回目 45、3回目 45）、106.1 時間（1セッション平均 47.2 分）、59,570 発話（1セッション平均 441） |
| 翻訳 | ケバ取り版の、英語・中国語・韓国語・スペイン語・フランス語・ドイツ語・ヒンディー語への機械翻訳（GPT-6.2 Sol） | 135 セッション × 7 言語 |
| 時点ごとの評価 | クライエントの状態（気持ち・緊張・話す意欲）と、カウンセラーの発言への反応（的確さ・気持ちへの影響・応答のしやすさ）、−3〜+3 | 2,700 件（1セッションあたり約 20） |
| セッション後のアンケート | クライエント：17 項目と自由記述。カウンセラー：クライエントの評価の予測、セッションの記録、ロールプレイの質 | 135 + 135 件 |
| 前回のふりかえり | 2回目・3回目の前にクライエントが読んだ、前回のセッションの要約 | 90 件 |
| シナリオ | クライエントが演じた人物のシナリオシート（2回目・3回目までに起きることを含む） | 45 件 |
| 参加者 | 性別と年齢層。カウンセラーの経験年数と資格 | クライエント 45 名、カウンセラー 16 名 |
| 映像・音声 | 参加者ごとの映像・音声と、二人を並べた映像 | 135 セッション、申請制 |

映像・音声以外は、すべて自由に利用できます。ロールプレイという性質と、カウンセリングのプライバシーへの配慮から、参加者には実名を使わないよう依頼し、クライエント役には自分自身の悩みではなく、シナリオの悩みについて話してもらいました。それでも、テキスト中の人名はタグに置き換えています（[匿名化](hf/KokoroChat-M3/README_ja.md#-匿名化)）。すべてのファイルと項目の説明は[データカード](hf/KokoroChat-M3/README_ja.md)にあります。

## 🔄 データの収集方法

<p align="center">
  <img src="assets/data_collection.png" alt="データ収集の流れ：シナリオの作成、参加者とマッチング、複数セッションのロールプレイ、セッション後の評価" width="900">
</p>

1. **シナリオ**：KokoroChat の 6,589 対話から絞り込み、LLM で 309 件のシナリオシートを作成しました。ロールプレイヤーが選んだ 45 件は、専門家が確認しています。
2. **参加者とマッチング**：ロールプレイヤーがシナリオを1つ選び、カウンセラーが日程に合わせて担当します。3回とも同じ組み合わせです。
3. **複数セッションのロールプレイ**：各セッションは 40〜50 分のビデオ通話で、録画し、話者ごとに書き起こしました。
4. **評価**：各セッションの後、クライエントは録画を見返して時点ごとに評価し、二人ともアンケートに回答しました。

収集に使った Web システムは [`collection_system/`](collection_system/README_ja.md) で公開しています。

## 📥 データの入手方法

本データセットは、Hugging Face 🤗 の2つのリポジトリで配布します。

| 対象 | 場所 | 入手方法 |
|---|---|---|
| 書き起こし（逐語版・ケバ取り版）と翻訳、時点ごとの評価、アンケート、前回のふりかえり、シナリオ、参加者の属性 | [🤗 ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)、または本 GitHub リポジトリの [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) | 自由に利用可（個人を特定し得る情報を除去済み） |
| 映像・音声 | [🤗 ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | 申請制 |

映像・音声を利用するには、Hugging Face にサインインし、[KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) のページにある利用申請フォームを送信してください。著者が申請を1件ずつ審査し、データ利用規約に基づいて提供します。フォームは所属機関のメールアドレスを使って正確にご記入ください。ご本人と所属を確認できない申請はお断りします。記入内容の誤りにより却下された場合は、Hugging Face のユーザー名を添えて、第一著者（qizhiyang1@gmail.com）までメールでご連絡ください。

### 本リポジトリの内容

| フォルダ | 内容 |
|---|---|
| [`collection_system/`](collection_system/) | データ収集システムのソースコード |
| [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) | Hugging Face のテキスト用リポジトリと同じ内容（データカードとデータファイル） |
| [`hf/KokoroChat-M3-Video/`](hf/KokoroChat-M3-Video/) | 映像・音声用リポジトリのデータカードとデータ利用規約（映像・音声ファイルは Hugging Face のみ） |
| [`evaluation/`](evaluation/) | 時点ごとの評価の予測を評価するスクリプト（論文の評価指標と 2 つのベースライン） |
| [`prompts/`](prompts/) | ケバ取り版と翻訳の作成に使ったプロンプト |
| `assets/` | この README で使っている画像 |

`hf/` 以下のフォルダは自動で Hugging Face に反映されるため、内容は Hugging Face と同じです。

## 📏 評価

論文のベンチマークタスクは、`moment_ratings.jsonl` の各時点におけるクライエントの 6 項目の評価（`a1`–`a3`、`b1`–`b3`、−3〜+3）を予測することです。

**データの分割**：`hf/KokoroChat-M3/data/folds.json` に、論文で用いたカウンセラー単位の 3 分割交差検証を示します（各分割にカウンセラー 5–6 名、クライエント 15 名、45 セッション）。同じカウンセラーのセッションはすべて同じ分割に入り、各クライエントの担当カウンセラーは 1 名なので、テストセッションのクライエントとカウンセラーは学習データに現れません。分割 *k* をテストするときは残りの 2 分割で学習し、早期終了やモデル選択には分割 (*k* + 1) mod 3 の `dev_counselor` のセッションを学習から除いて用います。

**評価指標**：
- **セッション内 Spearman 相関 ρ<sub>w</sub>**（主指標）：各セッションの各項目について、20 時点での予測と実際の評価の Spearman 相関を求め、6 項目で平均したうえでセッション間で平均します。クライエントがどの時点でより良く、どの時点でより悪く感じたかをモデルが区別できるかを測ります。あるセッション内で予測が一定の場合は ρ = 0 とし、実際の評価が一定の「セッション–項目」の組は除きます。
- **トレンド除去後の ρ<sub>w</sub>**：A 項目の評価はセッションが進むにつれて上がる傾向があり、この傾向に沿って予測するだけで正の ρ<sub>w</sub> が得られます。そこで各セッション内で、予測と実際の評価の両方から時間（`time_sec`）に対する線形トレンドを除いてから ρ<sub>w</sub> を計算します。
- **MAE**：元の尺度での平均絶対誤差です。各クライエントの全体的な水準を正しく推定できているかも反映します。

[`evaluation/evaluate.py`](evaluation/evaluate.py) は予測ファイルからこれらの指標を計算し、交差検証による 2 つのベースラインも作成します（Python の numpy と scipy が必要で、ベースラインには scikit-learn も必要です）。予測のない時点は 0 として扱います。`--compare` は論文と同じく、セッション単位の対応のある Wilcoxon 符号順位検定を行います。

```bash
python evaluate.py --data hf/KokoroChat-M3/data --pred predictions.jsonl   # 1 行に 1 時点：session_id, utterance_id, a1 … b3
python evaluate.py --data hf/KokoroChat-M3/data --baseline position --out position.jsonl
```

| ベースライン（全 135 セッション） | ρ<sub>w</sub> | トレンド除去後の ρ<sub>w</sub> | MAE |
|---|---|---|---|
| 学習分割の平均値 | .000 | .000 | 1.149 |
| 位置（セッション内の相対時間、リッジ回帰） | .204 | .000 | 1.141 |

## 💬 ご質問

ご質問のある方は、GitHub の [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) または Hugging Face の [Discussions](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions) に投稿いただくか、第一著者の [Zhiyang Qi](https://zhiyangqi.github.io/) までお気軽にご連絡ください。

## 📜 ライセンス

| 対象 | ライセンス |
|---|---|
| 書き起こし（逐語版・ケバ取り版）と翻訳、時点ごとの評価、アンケート、前回のふりかえり、シナリオ、参加者の属性 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| 映像・音声 | [KokoroChat-M³ 映像・音声データ利用規約](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE_ja.md)（申請制） |
| データ収集システム（`collection_system/`） | [MIT](collection_system/LICENSE) |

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
