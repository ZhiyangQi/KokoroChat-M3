---
license: other
license_name: kokorochat-m3-video-dua
license_link: LICENSE.md
configs:
- config_name: default
  data_files: metadata.jsonl
language:
- ja
pretty_name: KokoroChat-M³ (Audio and Video)
tags:
- counseling
- psychological-counseling
- dialogue
- multimodal
- multi-session
- video
- audio
- japanese
extra_gated_heading: "Request access to KokoroChat-M³ (Audio and Video) / 映像・音声データの利用申請"
extra_gated_description: "Requests are reviewed manually by the authors. Please fill in every field carefully and accurately, and use your institutional email address. If we cannot verify your identity and affiliation from the information you provide, we will reject the request. Note that Hugging Face does not allow a rejected account to request access again. If your request is rejected because of a mistake in the form, please email the first author (qizhiyang1@gmail.com) with your Hugging Face username. / 申請は著者が個別に審査します。各項目を正確にご記入いただき、メールアドレスは所属機関のものをご使用ください。記入内容からご本人と所属を確認できない場合は、申請をお断りします。Hugging Face の仕様上、却下されたアカウントから再度申請することはできませんので、ご注意ください。記入内容の誤りにより却下された場合は、Hugging Face のユーザー名を添えて、第一著者（qizhiyang1@gmail.com）までメールでご連絡ください。"
extra_gated_prompt: |-
  The video and audio recordings contain the faces and voices of the participants. Access is granted under the [KokoroChat-M³ Audio and Video Data Use Agreement](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md). In short: (1) non-commercial academic research only (researchers at companies may also apply); (2) no attempt to identify any participant; (3) no sharing of the recordings with anyone other than the team members named in your request (processing them with commercial AI APIs is allowed); (4) derived data and trained models may be published under non-commercial terms, except excerpts of the recordings (images, frames, audio clips), face or speaker embeddings, and features from which a voice can be reconstructed; models that generate speech or video, and what they generate, may be published if they cannot reproduce a specific participant's voice or face; nothing that could substitute for the recordings (such as frame-level features or re-generated versions of all or most sessions) may be published; (5) no publication of images, frames, or audio clips in which a participant could be recognized; (6) cite the KokoroChat-M³ and KokoroChat papers in any publication, and in the documentation of any data, models, or code you release that were made with the data.

  映像・音声には参加者の顔と声が含まれています。利用は[「KokoroChat-M³ 映像・音声データ利用規約」](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE_ja.md)に基づいて許可されます。概要：(1) 非営利の学術研究に限る（企業の研究者も申請可）、(2) 参加者の特定を試みない、(3) 録画は申請時に記載したチームメンバー以外に共有しない（商用 AI の API での処理は可）、(4) 派生データや学習済みモデルは非営利の条件で公開できる（録画から切り出した画像・映像フレーム・音声クリップ、顔や話者の埋め込み、声を復元できる特徴量は不可。音声や映像を生成するモデルとその生成物は、特定の参加者の声や顔を再現できなければ公開可。大部分のセッションのフレーム単位の特徴量や生成し直した録画など、本データの代わりになるものは公開しない）、(5) 参加者を認識できる画像・映像フレーム・音声を公開しない、(6) 本データを利用した発表、および本データを用いて作成し公開するデータ・モデル・コードの説明では、KokoroChat-M³ および KokoroChat の論文を引用する。
extra_gated_button_content: "Agree and request access / 同意して申請"
extra_gated_fields:
  Full name / 氏名: text
  Affiliation / 所属: text
  Position / 職位:
    type: select
    options:
      - Professor / 教授
      - Associate Professor / 准教授
      - Lecturer / 講師
      - Assistant Professor / 助教
      - Researcher / 研究員
      - Postdoctoral researcher / ポスドク研究員
      - PhD student / 博士課程学生
      - Master's student / 修士課程学生
      - Undergraduate student / 学部生
      - label: Other / その他
        value: other
  Institutional email / 所属機関のメールアドレス: text
  Lab or personal website (write N/A if none) / 研究室または個人のWebページ（ない場合は N/A）: text
  Supervisor (students only; write N/A otherwise) / 指導教員（学生のみ。該当しない場合は N/A）: text
  Intended use (1–2 sentences) / 利用目的（1〜2文）: text
  Team members who will use the data (names and affiliations; write N/A if none) / 利用するチームメンバー（氏名・所属。いない場合は N/A）: text
  I have read and agree to the Data Use Agreement / データ利用規約を読み、同意します: checkbox
---

<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

**English** | [日本語](README_ja.md) | [中文](README_zh.md)

</div>

[![Data Use Agreement](https://img.shields.io/badge/License-Data%20Use%20Agreement-lightgrey.svg)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³ (Audio and Video)

This repository contains the **video and audio** of [KokoroChat-M³](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3), a multimodal, multi-session Japanese role-playing counseling dataset with moment-level client feedback.

> This repository holds the recordings of all 135 sessions in the text repository (106.1 hours, about 319 GB).

## 📦 What's in this repository

| File | What it is |
|---|---|
| `data/<session_id>/counselor.mp4`, `client.mp4` | Each person's recording as LiveKit saved it, with its video and audio both moved to start at 0 s: the video is not re-encoded (except in six sessions and three other recordings; see below), and the audio is cut where the first video frame begins and re-encoded (AAC 160 kb/s). 1280×720, 30 fps, H.264, with AAC audio (44.1 kHz, stereo). About 0.3–1.3 GB per file |
| `data/<session_id>/counselor.flac`, `client.flac` | Each person's audio, 16 kHz mono FLAC, on the session timeline. About 10–45 MB per file |
| `data/<session_id>/side_by_side.mp4` | Both people side by side (counselor left, client right), 1280×360, 25 fps, with both voices mixed. This is the video the client replayed to give the moment-level ratings. About 45–140 MB per file |
| `features/<session_id>/<role>_*.parquet` | Features of each person, on the session timeline: facial expression and head pose for every video frame, face landmarks 5 times a second, and voice features every 10 ms and per utterance (see below). About 13 GB in all |
| `metadata.jsonl` | One line per file: session, counselor ID, role, kind, `offset_sec` (and how it was found), for joined files the recordings they were made from, duration, resolution, frame rate, sample rate, size, and SHA-256 |

`session_id` is the same as in the text repository (e.g. `C10-S1` = case C10, 1st session).

**Timeline.** All times in the text repository (`start`/`end` in `dialogues.jsonl` and the time points in `moment_ratings.jsonl`) are seconds on the session timeline. `side_by_side.mp4` and the FLAC files are on this timeline. Each person's MP4 starts `offset_sec` seconds into the session (at most about 11 seconds, and about 55 seconds for the client of C51-S1; see `metadata.jsonl`), so time `t` on the session timeline is `t − offset_sec` in that MP4. In every MP4 the video and the audio start at 0 s and there is a frame every 1/30 s, so frame `i` (counting from 0) is at `offset_sec + i/30` on the session timeline. (In the recordings as LiveKit saved them the video started 0–2.3 s after the audio, when the camera's first frame arrived; that sound is not in the MP4, but it is in the FLAC file.) The audio of `side_by_side.mp4` lags its picture by about 20 ms (encoder delay).

**Interrupted sessions.** In six sessions (C16-S2, C23-S1, C26-S1, C30-S2, C50-S3, C51-S1) the call was interrupted and the two people joined again, so there were several recordings per person. Each person's recordings were joined into one `counselor.mp4` / `client.mp4` on the session timeline, with black frames and silence while that person was not in the call (gaps of up to about 3 seconds). Unlike the other MP4s, these files are re-encoded (H.264, CRF 18, 30 fps; AAC 160 kb/s). The client's recordings of C10-S1, C10-S2 and C10-S3 did not have a frame every 1/30 s, so they were re-encoded in the same way at a constant 30 fps (each frame shows the latest recorded frame at or before its time). `joined_from` in `metadata.jsonl` lists the recordings each file was made from, with their offsets. In three of these recordings the microphone recorded no sound; they could not be aligned by audio and are placed at the start of their stretch (see `align_method` in `joined_from`).

**Features.** `features/<session_id>/` holds features of each person (`<role>` = `counselor` or `client`), extracted from the recordings with MediaPipe Face Landmarker and openSMILE (eGeMAPSv02). `t` is seconds on the session timeline.

| File | Rate | Columns |
|---|---|---|
| `<role>_face.parquet` | every video frame (30 fps) | `t`, `frame`, `face` (1 if a face was found), 52 blendshape scores (0–1), head pose `yaw`, `pitch`, `roll`, `tx`, `ty`, `tz` |
| `<role>_landmarks.parquet` | every 6th frame (5 fps) | `t`, `frame`, the 478 face-mesh points `x0`–`x477`, `y0`–`y477`, `z0`–`z477` (x and y relative to the image, z relative depth) |
| `<role>_egemaps_lld.parquet` | every 10 ms | `t`, 25 eGeMAPSv02 low-level descriptors of `<role>.flac` (loudness, F0, jitter, shimmer, formants, MFCC 1–4, …) |
| `<role>_egemaps_utt.parquet` | per utterance | `utterance_id`, `start`, `end`, 88 eGeMAPSv02 functionals of that person's utterances in `dialogues.jsonl` |

Frames with no face found have `face` = 0 and empty values (no face was found in any frame of the client of C08-S1). `frame` is the frame index in the person's MP4, so `t` = `offset_sec` + `frame`/30. Values are float16 (utterance functionals float32). The features are part of the Data covered by the agreement below.

**Download only what you need.** The side-by-side videos and the FLAC files are about 20 GB in all; the individual MP4s are about 287 GB; the features about 13 GB.

```python
from huggingface_hub import snapshot_download

# Light: side-by-side videos, each person's audio, and the metadata
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset",
                  allow_patterns=["metadata.jsonl", "data/*/side_by_side.mp4", "data/*/*.flac"])

# One session in full
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["data/C10-S1/*"])

# Features only (about 13 GB), with the metadata
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["metadata.jsonl", "features/*"])
```

## 🔑 Access

Because the recordings contain the participants' faces and voices, this part of the dataset is available **on application only**:

1. Sign in to Hugging Face and fill in the access request form on this page. Please fill in every field carefully and accurately, and use your institutional email address: if we cannot verify your identity and affiliation from the form, we will reject the request, and Hugging Face does not allow a rejected account to request access again. If your request is rejected because of a mistake in the form, please email the first author (qizhiyang1@gmail.com) with your Hugging Face username. List all team members who will use the data; they do not need to apply separately.
2. The authors review each request manually.
3. Once approved, you can download the files with `huggingface_hub` or `datasets` using your own access token.

Transcripts, moment-level ratings, questionnaires, session recaps, scenarios, and participant attributes are openly available in [ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3).

## 💬 Questions

If you have any questions, please open a discussion in the [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/discussions) tab of this repository or an [issue on GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/issues), or feel free to contact the first author, [Zhiyang Qi](https://zhiyangqi.github.io/).

## 📜 License

The video and audio are provided under the [KokoroChat-M³ Audio and Video Data Use Agreement](LICENSE.md) ([日本語訳](LICENSE_ja.md), [中文译文](LICENSE_zh.md)). The transcripts and other text data in [ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3) are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

<a id="citation"></a>

## 📝 Citation

If you use this dataset, please cite our paper and KokoroChat, from which our role-play scenarios are drawn:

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
