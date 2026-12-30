
<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

[English](README.md) | [日本語](README_ja.md) | **中文**

</div>

[![Data Use Agreement](https://img.shields.io/badge/License-Data%20Use%20Agreement-lightgrey.svg)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³（视频与音频）

本仓库包含 [KokoroChat-M³](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)（一个多模态、多会话、含时间点级来访者反馈的日语角色扮演心理咨询对话数据集）的**视频和音频**。

> 本仓库存放了文本仓库中全部 135 场会话的录像（106.1 小时，约 319 GB）。

## 📦 本仓库的内容

| 文件 | 内容 |
|---|---|
| `data/<session_id>/counselor.mp4`、`client.mp4` | 每个人的录像（LiveKit 保存的原文件），视频和音频都调整为从 0 秒开始：视频未重新编码（6 场会话和另外 3 段录像除外，见下文）；音频去掉了第一帧画面之前的部分，并重新编码（AAC 160 kb/s）。1280×720、30 fps、H.264，音频为 AAC（44.1 kHz、立体声）。每个文件约 0.3–1.3 GB |
| `data/<session_id>/counselor.flac`、`client.flac` | 每个人的音频（16 kHz、单声道、FLAC），已对齐到会话时间轴。每个文件约 10–45 MB |
| `data/<session_id>/side_by_side.mp4` | 两人左右并排的视频（左为咨询师，右为来访者），1280×360、25 fps，附两人混合的音频。这是来访者做时刻评分时回看的视频。每个文件约 45–140 MB |
| `features/<session_id>/<role>_*.parquet` | 每个人的特征（会话时间轴）：视频每一帧的表情和头部姿态、每秒 5 次的人脸关键点、每 10 ms 和每句话的声学特征（见下文）。合计约 13 GB |
| `metadata.jsonl` | 每个文件一行：会话、咨询师 ID、角色、类型、`offset_sec`（及其求法）、拼接文件所用的原始录像、时长、分辨率、帧率、采样率、大小、SHA-256 |

`session_id` 与文本仓库相同（例如 `C10-S1` ＝ 个案 C10 的第 1 次会话）。

**时间轴：** 文本仓库中的所有时间（`dialogues.jsonl` 的 `start`/`end`、`moment_ratings.jsonl` 的时刻）都是会话时间轴上的秒数。`side_by_side.mp4` 和 FLAC 文件都在这条时间轴上。每个人的 MP4 从会话开始后 `offset_sec` 秒开始（最多约 11 秒，只有 C51-S1 的来访者约 55 秒，见 `metadata.jsonl`），因此会话时间 `t` 在该 MP4 中对应 `t − offset_sec`。所有 MP4 的视频和音频都从 0 秒开始，每 1/30 秒一帧，因此第 `i` 帧（从 0 开始数）在会话时间轴上位于 `offset_sec + i/30` 秒。（LiveKit 保存的原始录像中，视频要等摄像头的第一帧到达才开始，比音频晚 0–2.3 秒；这段声音不在 MP4 中，但在 FLAC 文件里。）`side_by_side.mp4` 的音频比画面晚约 20 ms（编码器延迟）。

**中途断开的会话：** 有 6 场会话（C16-S2、C23-S1、C26-S1、C30-S2、C50-S3、C51-S1）通话中途断开，两人重新进入，因此每人有多段录像。我们按会话时间轴把每个人的录像拼接成一个 `counselor.mp4` / `client.mp4`，此人不在通话中的时段（最长约 3 秒）为黑屏和静音。与其他 MP4 不同，这些文件经过重新编码（H.264、CRF 18、30 fps；AAC 160 kb/s）。此外，C10-S1、C10-S2、C10-S3 来访者的录像并非每 1/30 秒都有一帧，因此也用同样的方法重新编码为恒定 30 fps（每一帧显示该时刻或之前最近的一帧）。`metadata.jsonl` 中的 `joined_from` 列出了每个文件所用的原始录像及其偏移。其中有 3 段原始录像的麦克风没有录到声音，无法用音频对齐，因此放在所在区间的开头（见 `joined_from` 中的 `align_method`）。

**特征：** `features/<session_id>/` 中是用 MediaPipe Face Landmarker 和 openSMILE（eGeMAPSv02）从每个人（`<role>` 为 `counselor` 或 `client`）的录像中提取的特征。`t` 是会话时间轴上的秒数。

| 文件 | 间隔 | 列 |
|---|---|---|
| `<role>_face.parquet` | 视频每一帧（30 fps） | `t`、`frame`、`face`（检测到人脸为 1）、52 个表情系数（0–1）、头部姿态 `yaw`、`pitch`、`roll`、`tx`、`ty`、`tz` |
| `<role>_landmarks.parquet` | 每 6 帧一次（5 fps） | `t`、`frame`、人脸网格 478 个点的 `x0`–`x477`、`y0`–`y477`、`z0`–`z477`（x、y 为相对图像的比例，z 为相对深度） |
| `<role>_egemaps_lld.parquet` | 每 10 ms | `t`、`<role>.flac` 的 25 个 eGeMAPSv02 低层描述符（响度、F0、jitter、shimmer、共振峰、MFCC 1–4 等） |
| `<role>_egemaps_utt.parquet` | 每句话 | `utterance_id`、`start`、`end`、`dialogues.jsonl` 中此人每句话的 88 个 eGeMAPSv02 统计量 |

未检测到人脸的帧 `face` 为 0，数值为空（C08-S1 的来访者所有帧都未检测到人脸）。`frame` 是此人 MP4 中的帧号，`t` = `offset_sec` + `frame`/30。数值为 float16（每句话的统计量为 float32）。特征也属于下文使用协议所说的"数据"。

**按需下载：** 并排视频和 FLAC 合计约 20 GB，每人的 MP4 约 287 GB，特征约 13 GB。

```python
from huggingface_hub import snapshot_download

# 轻量版：并排视频、每个人的音频和元数据
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset",
                  allow_patterns=["metadata.jsonl", "data/*/side_by_side.mp4", "data/*/*.flac"])

# 下载一场会话的全部文件
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["data/C10-S1/*"])

# 只下载特征（约 13 GB）和元数据
snapshot_download("ZhiyangQi/KokoroChat-M3-Video", repo_type="dataset", allow_patterns=["metadata.jsonl", "features/*"])
```

## 🔑 申请使用

由于录像中包含参与者的面部和声音，这部分数据**仅通过申请提供**：

1. 登录 Hugging Face，填写[数据页面](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)上的使用申请表。请认真、准确地填写各项内容，并使用所在机构的邮箱。如果无法根据所填信息确认您的身份和所属机构，我们将拒绝申请；另外，Hugging Face 不允许被拒绝的账号再次申请。如果因填写信息有误而被拒绝，请发邮件给第一作者（qizhiyang1@gmail.com），并附上您的 Hugging Face 用户名。请列出所有会使用数据的团队成员，列出的成员无需单独申请。
2. 作者会逐一人工审核申请。
3. 申请通过后，即可使用您自己的访问令牌，通过 `huggingface_hub` 或 `datasets` 下载文件。

转录文本、时刻评分、问卷、会话回顾、剧本和参与者属性可在 [ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3) 中自由获取。

## 💬 疑问

如有任何问题，欢迎在本仓库的 [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/discussions) 页面或 GitHub 的 [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) 中提问，也可以直接联系第一作者 [Zhiyang Qi](https://zhiyangqi.github.io/)。

## 📜 许可

视频和音频依据 [KokoroChat-M³ 视频与音频数据使用协议](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE_zh.md)（以[英文版](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)为准）提供。[ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3) 中的转录文本等文本数据以 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 发布。

<a id="citation"></a>

## 📝 引用

如果使用本数据，请引用我们的论文，以及作为角色扮演场景来源的 KokoroChat：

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
