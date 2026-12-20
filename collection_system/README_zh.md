<p align="center"><a href="README.md">English</a> | <a href="README_ja.md">日本語</a> | <b>中文</b></p>

# KokoroChat-M³ 数据收集系统

这是收集 KokoroChat-M³ 时使用的 Web 系统。专业咨询师与扮演来访者角色的参与者通过视频通话进行角色扮演心理咨询。系统会录制并转录每次会话，之后来访者角色一边回看录像，一边给出时间点级的反馈。

> 系统界面为日语。各项功能的详细说明见 [MANUAL_ja.md](MANUAL_ja.md)（日语），Google Cloud 上的部署与运维见 [infra/README.md](infra/README.md)（日语）。

<p align="center">
  <img src="assets/data_collection.png" alt="数据收集流程" width="900">
</p>
<p align="center"><em>数据收集流程</em></p>

## ✨ 功能

- **账号与角色**：来访者角色、咨询师、运营人员和研究者用 ID 和密码登录，每个角色只能看到自己的页面。
- **电子知情同意**：参与者需要阅读研究说明文书和同意书，勾选所有确认项并输入姓名（电子签名）后，才能使用系统。
- **场景选择**：每位来访者角色选择一个要扮演的人物设定（场景）。同一个场景只能被一人选择，每个话题的人数也有上限。
- **日程安排**：来访者角色以 30 分钟为单位登记每周可参加的时间，咨询师选择要负责的来访者角色，并确定每周一次、共三次会话的日程。
- **设备检查**：参与者可以在会话前检查摄像头、麦克风、扬声器和网络速度。
- **入室条件**：每次进入会话房间前，页面会用约 15 秒检测网络；网络不足（上行低于 1.2 Mbps、丢包率超过 3%、延迟超过 300 ms）、使用手机或平板、或摄像头画面为竖屏时，无法进入。网络检测可以用 `python -m scripts.admin netgate off` 关闭。
- **视频通话与录制**（[LiveKit](https://livekit.io/)）：两人都进入房间后自动开始录制，任何一方离开即停止。每人录制一个 MP4，另外录制混合了两人声音的房间整体音频。
- **自动处理**（Cloud Run 作业）：
  - 将每人的音频与房间整体音频做互相关比对，对齐录像时间
  - 生成两人并排的视频
  - 用 Silero VAD 检测语音区间，并用 OpenAI 的语音识别 API 转录
  - 将转录切分为话轮，并设置 10 个固定的评分时间点
- **时间点级来访者反馈**：来访者角色一边回看录像，一边对 10 个固定时间点和自己选择的 10 个时刻进行评分，内容包括自身状态（A1–A3）和对咨询师上一句话的反应（B1–B3），均为 −3 到 +3 的七级量表。
- **会话后问卷**：分别有来访者角色用和咨询师用的问卷，题目文字在 `app/items.py` 中。
- **前次回顾**：第二次和第三次会话前，向来访者角色展示由 LLM 生成的此前会话摘要。
- **数据导出**：研究者可以下载一个 ZIP，其中以 CSV 文件的形式包含全部评分、问卷和转录。

<p align="center">
  <img src="assets/appendix_system.png" alt="系统主要界面" width="800">
</p>
<p align="center"><em>主要界面：(a) 场景选择，(b) 每周可参加时间登记，(c) 在线会话，(d) 时间点级反馈，(e, f) 会话后问卷。图中文字已翻译为英语，实际界面为日语。</em></p>

## 🚀 快速开始（本地）

需要：Python 3.9 及以上。处理录像时还需要 ffmpeg。

```bash
cd collection_system
bash start.sh
```

然后打开 http://localhost:8000 。首次运行时，`start.sh` 会创建虚拟环境和演示数据，并在终端显示演示用的 ID 和密码，同时保存到 `data/logins.txt`。`demo/` 中的演示录像是合成的（彩色方块加字幕，对话为虚构），可以用 `python scripts/build_demo_media.py` 重新生成。

在本地运行时，数据保存在 SQLite 中，文件保存在磁盘上。使用视频通话需要配置 LiveKit（见下文）。

处理录像前，请先下载 Silero VAD 模型（MIT 许可）：

```bash
curl -L -o app/data/silero_vad.onnx \
  https://raw.githubusercontent.com/snakers4/silero-vad/v5.1.2/src/silero_vad/data/silero_vad.onnx
```

## ⚙️ 配置

所有设置都通过环境变量进行，完整列表见 [.env.example](.env.example)。主要的有：

| 变量 | 用途 |
|---|---|
| `EVAL_BACKEND` / `EVAL_STORAGE` | `sqlite` / `local`（默认），在 Google Cloud 上为 `firestore` / `gcs` |
| `EVAL_BUCKET`、`GOOGLE_CLOUD_PROJECT` | Cloud Storage 存储桶和项目（仅 Google Cloud） |
| `LIVEKIT_URL`、`LIVEKIT_API_KEY`、`LIVEKIT_API_SECRET` | 视频通话使用的 LiveKit 项目 |
| `LIVEKIT_EGRESS_GCP_KEY` | LiveKit 上传录像用的服务账号密钥（仅可写入） |
| `OPENAI_API_KEY` 或 `EVAL_OPENAI_SECRET` | 语音识别和前次回顾 |
| `EVAL_DATA_KEY` 或 `EVAL_DATA_KEY_SECRET` | 加密所保存密码副本的密钥 |
| `EVAL_ETHICS_NO` | 显示在知情同意页面上的伦理审查批准号（可选） |

评分时间点的数量、期限、会话间隔、收集期的结束日期等研究条件，在 `app/config.py` 中设置。

## ☁️ 部署到 Google Cloud

`infra/terraform` 用于配置 Cloud Run、Firestore、Cloud Storage、Artifact Registry 和 Secret Manager，`infra/deploy.sh` 通过 Cloud Build 构建并部署应用。凭据只保存在 Secret Manager 中（`livekit-api-key`、`livekit-api-secret`、`livekit-egress-key`、`openai-api-key`、`app-data-key`），不会出现在代码、Terraform 状态文件或本仓库中。详情见 [infra/README.md](infra/README.md)。

## 🔧 用于您自己的研究

- **场景**：`app/data/scenarios.json` 中有两个用于展示格式的虚构示例，完整的场景集将随数据集一同发布。
- **知情同意文本**：`app/data/consent.json` 是模板。请用 `python -m scripts.consent_from_docx 说明文书.docx 同意书.docx --version "..."` 从获批的 Word 文件重新生成。
- **评分项目与问卷**：`app/items.py`
- **使用说明页面**：参与者使用说明中用到的界面截图（`app/static/guide/*.jpg`）未包含在本仓库中。
- **部署地点**：如果参与者所在地区访问 Google Cloud 或 LiveKit Cloud 不稳定，可能需要调整部分设定，例如改在可访问的服务器上以本地模式运行、自行部署 LiveKit 服务器、更改录像的保存位置（`app/live.py`）。

## 📜 许可

代码以 [MIT 许可](LICENSE)发布。随附的 LiveKit 客户端 SDK（`app/static/vendor/`）采用 Apache-2.0 许可，需另行下载的 Silero VAD 模型采用 MIT 许可。

如果使用本系统，请引用 KokoroChat-M³ 的论文（见[主页 README](../README_zh.md#citation)）。
