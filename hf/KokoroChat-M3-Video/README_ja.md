
<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

[English](README.md) | **日本語** | [中文](README_zh.md)

</div>

[![Data Use Agreement](https://img.shields.io/badge/License-Data%20Use%20Agreement-lightgrey.svg)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³（映像・音声）

本リポジトリには、[KokoroChat-M³](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)（マルチモーダル・複数セッションの日本語ロールプレイ心理カウンセリング対話データセット、時点ごとのクライエント評価付き）の**映像・音声**が含まれます。

> テキストのリポジトリにある 135 セッションすべての録画を置いています（106.1 時間、約 319 GB）。

## 📦 本リポジトリの内容

| ファイル | 内容 |
|---|---|
| `data/<session_id>/counselor.mp4`、`client.mp4` | 各人の録画（LiveKit が保存したもの）。映像と音声がともに 0 秒から始まるようにしています：映像は再エンコードしていません（6 セッションとほか 3 つの録画を除く、下記参照）。音声は映像の最初のフレームより前を切り、再エンコードしています（AAC 160 kb/s）。1280×720、30 fps、H.264、音声は AAC（44.1 kHz、ステレオ）。1ファイル約 0.3〜1.3 GB |
| `data/<session_id>/counselor.flac`、`client.flac` | 各人の音声（16 kHz、モノラル、FLAC）。セッションの時間軸に合わせてあります。1ファイル約 10〜45 MB |
| `data/<session_id>/side_by_side.mp4` | 二人を左右に並べた映像（左がカウンセラー、右がクライエント）。1280×360、25 fps、二人の声をまとめた音声つき。クライエントが時点ごとの評価をするときに見返した映像です。1ファイル約 45〜140 MB |
| `features/<session_id>/<role>_*.parquet` | 各人の特徴量（セッションの時間軸）：映像の毎フレームの表情と頭の向き、1秒に5回の顔のランドマーク、10 ms ごとと発話ごとの音声特徴量（下記参照）。合計約 13 GB |
| `metadata.jsonl` | 1ファイルにつき1行：セッション、カウンセラー ID、役割、種類、`offset_sec`（とその求め方）、つなげたファイルの元の録画、長さ、解像度、フレームレート、サンプリング周波数、サイズ、SHA-256 |

`session_id` はテキストのリポジトリと同じです（例：`C10-S1` ＝ ケース C10 の1回目）。

**時間軸：** テキストのリポジトリの時刻（`dialogues.jsonl` の `start`/`end`、`moment_ratings.jsonl` の時点）は、すべてセッションの時間軸での秒数です。`side_by_side.mp4` と FLAC はこの時間軸に合わせてあります。各人の MP4 は、セッション開始から `offset_sec` 秒後に始まるため（最大で約 11 秒、C51-S1 のクライアントのみ約 55 秒。`metadata.jsonl` を参照）、セッションの時刻 `t` は、その MP4 では `t − offset_sec` になります。どの MP4 も映像と音声が 0 秒から始まり、1/30 秒ごとにフレームがあるため、フレーム `i`（0 から数える）はセッションの時間軸で `offset_sec + i/30` 秒です（LiveKit が保存した録画では、カメラの最初のフレームが届くまで映像が音声より 0〜2.3 秒遅れて始まっていました。その間の音声は MP4 にはありませんが、FLAC には入っています）。`side_by_side.mp4` の音声は、映像より約 20 ms 遅れています（エンコーダーの遅延）。

**途中で切れたセッション：** 6 セッション（C16-S2、C23-S1、C26-S1、C30-S2、C50-S3、C51-S1）は通話が途中で切れ、二人が入り直したため、各人の録画が複数ありました。これらは各人の録画をセッションの時間軸に沿って1つの `counselor.mp4` / `client.mp4` につなげ、その人が通話にいなかった間（最大で約 3 秒）は黒い画面と無音にしています。ほかの MP4 と異なり、これらは再エンコードしています（H.264、CRF 18、30 fps、AAC 160 kb/s）。また、C10-S1・C10-S2・C10-S3 のクライアントの録画は 1/30 秒ごとにフレームがそろっていなかったため、同じ方法で一定の 30 fps に再エンコードしています（各フレームには、その時刻以前の最後のフレームを表示）。`metadata.jsonl` の `joined_from` に、元の録画とそのオフセットを記載しています。元の録画のうち 3 つはマイクに音が入っておらず、音声で位置を合わせられないため、その区間の先頭に置いています（`joined_from` の `align_method` を参照）。

**特徴量：** `features/<session_id>/` に、各人（`<role>` は `counselor` または `client`）の録画から MediaPipe Face Landmarker と openSMILE（eGeMAPSv02）で抽出した特徴量を置いています。`t` はセッションの時間軸での秒数です。

| ファイル | 間隔 | 列 |
|---|---|---|
| `<role>_face.parquet` | 映像の毎フレーム（30 fps） | `t`、`frame`、`face`（顔を検出したら 1）、52 個のブレンドシェイプ（0〜1）、頭の向き `yaw`・`pitch`・`roll`・`tx`・`ty`・`tz` |
| `<role>_landmarks.parquet` | 6 フレームごと（5 fps） | `t`、`frame`、顔メッシュ 478 点の `x0`〜`x477`、`y0`〜`y477`、`z0`〜`z477`（x・y は画像に対する比率、z は相対的な奥行き） |
| `<role>_egemaps_lld.parquet` | 10 ms ごと | `t`、`<role>.flac` の eGeMAPSv02 低レベル記述子 25 種（ラウドネス、F0、ジッター、シマー、フォルマント、MFCC 1〜4 など） |
| `<role>_egemaps_utt.parquet` | 発話ごと | `utterance_id`、`start`、`end`、`dialogues.jsonl` にあるその人の発話ごとの eGeMAPSv02 統計量 88 種 |

顔を検出できなかったフレームは `face` が 0 で、値は空です（C08-S1 のクライアントは全フレームで顔を検出できませんでした）。`frame` はその人の MP4 でのフレーム番号で、`t` = `offset_sec` + `frame`/30 です。値は float16（発話ごとの統計量は float32）です。特徴量も、下記の利用規約の対象となる「データ」に含まれます。

**必要なものだけダウンロード：** 左右に並べた映像と FLAC は合わせて約 20 GB、各人の MP4 は約 287 GB、特徴量は約 13 GB です。

```python
from huggingface_hub import snapshot_download

# 軽量版：左右に並べた映像、各人の音声、メタデータ
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset",
                  allow_patterns=["metadata.jsonl", "data/*/side_by_side.mp4", "data/*/*.flac"])

# 1セッションをすべて
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["data/C10-S1/*"])

# 特徴量だけ（約 13 GB）とメタデータ
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["metadata.jsonl", "features/*"])
```

## 🔑 利用申請

録画には参加者の顔と声が含まれるため、このデータは**申請制**で提供します。

1. Hugging Face にサインインし、[データのページ](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)にある利用申請フォームに記入してください。各項目を正確にご記入いただき、メールアドレスは所属機関のものをご使用ください。記入内容からご本人と所属を確認できない場合は申請をお断りします。また、Hugging Face では却下されたアカウントから再度申請することはできません。記入内容の誤りにより却下された場合は、Hugging Face のユーザー名を添えて、第一著者（qizhiyang1@gmail.com）までメールでご連絡ください。データを利用するチームメンバーも全員記入してください。記入したメンバーは個別に申請する必要はありません。
2. 著者が申請を1件ずつ審査します。
3. 承認されると、ご自身のアクセストークンを使って `huggingface_hub` や `datasets` でファイルをダウンロードできます。

書き起こし、時点ごとの評価、アンケート、前回のふりかえり、シナリオ、参加者の属性は、[ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3) で自由に利用できます。

## 💬 ご質問

ご質問のある方は、このリポジトリの [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/discussions) タブまたは GitHub の [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) に投稿いただくか、第一著者の [Zhiyang Qi](https://zhiyangqi.github.io/) までお気軽にご連絡ください。

## 📜 ライセンス

映像・音声は、[KokoroChat-M³ 映像・音声データ利用規約](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE_ja.md)（[英語版](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)が正本）に基づいて提供します。[ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3) の書き起こしなどのテキストデータは、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) で公開しています。

<a id="citation"></a>

## 📝 引用

本データを利用する場合は、本論文と、ロールプレイのシナリオの元になった KokoroChat を引用してください。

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
