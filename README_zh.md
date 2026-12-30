<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<p align="center"><a href="README.md">English</a> | <a href="README_ja.md">日本語</a> | <b>中文</b></p>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Audio & Video](https://img.shields.io/badge/HuggingFace🤗-Audio%20%26%20Video-66ccff)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³

**多模态、多会话的日语角色扮演心理咨询对话数据集（含时间点级来访者反馈）**

## 🌟 概述

KokoroChat-M³ 是一个日语心理咨询数据集，会话通过在线视频通话进行。每场会话中，一位持证咨询师与一位角色扮演者对话，后者扮演剧本中设定的来访者。同一对咨询师和来访者每隔约一周进行三次会话，因此每个个案都能看到一位来访者的困扰在多次会话中的变化。每次会话结束后，来访者回看录像，在约 20 个时刻评价自己当时的感受，以及咨询师的话给自己带来的感受。

<p align="center">
  <img src="assets/teaser.png" alt="KokoroChat-M³ 的一个个案：三次会话，每次都有视频和音频、转录和来访者的时刻评分" width="560">
</p>
<p align="center"><sub><b>一个个案的三次会话</b>（示意）。每次会话都有双方的视频和音频、带时间戳的转录，以及来访者在 20 个时刻的评分：每张热图上面三行是来访者自身的状态，下面三行是对咨询师话语的反应。</sub></p>

**特点**

- **专业咨询师与角色扮演的来访者**：16 位持证咨询师（从业 6–26 年，平均 11.8 年）和 45 位角色扮演者。剧本取自 [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) 的对话，并经过专家审核；角色扮演者没有台词稿。
- **多会话**：每个个案三次会话，间隔约一周，其间来访者的生活中会发生新的事情。第 2、3 次会话前，来访者会读 LLM 写的上次会话摘要，咨询师会重读自己的记录。
- **多模态**：视频、音频，以及每条发话都带时间戳的日语转录（逐字版和清理版），另有 7 种语言的机器翻译。
- **时刻级来访者反馈**：每次会话，来访者对 10 个等间隔时刻和 10 个自选时刻按 6 个项目（−3 到 +3）打分，会话结束后双方都填写问卷。

## 📦 数据内容

| 数据 | 内容 | 规模 |
|---|---|---|
| 转录 | 咨询师和来访者带时间戳的发话，逐字版和清理版（由 GPT-6.2 Sol 删去填充词、改正语音识别错误） | 135 场（第1次 45、第2次 45、第3次 45），106.1 小时（每场平均 47.2 分钟），59,570 条发话（每场平均 441 条） |
| 翻译 | 清理版的英语、中文、韩语、西班牙语、法语、德语、印地语机器翻译（GPT-6.2 Sol） | 135 场 × 7 种语言 |
| 时刻评分 | 来访者的状态（心情、紧张程度、表达意愿）和对咨询师话语的反应（准确程度、情绪影响、回应难易），−3 到 +3 | 2,700 条（每场约 20 条） |
| 会话后问卷 | 来访者：17 个项目和自由填写；咨询师：对来访者评价的预测、会话记录、角色扮演质量 | 135 + 135 份 |
| 会话回顾 | 第 2、3 次会话前来访者阅读的上次会话摘要 | 90 篇 |
| 剧本 | 来访者扮演的人物设定（包括第 2、3 次会话前发生的事） | 45 个 |
| 参与者 | 性别和年龄段；咨询师的从业年数和资格 | 来访者 45 人，咨询师 16 人 |
| 视频和音频 | 每位参与者的视频和音频，以及两人并排的视频 | 135 场，需申请 |

除视频和音频外，所有数据都公开。考虑到角色扮演的性质以及心理咨询的隐私保护，我们要求参与者不使用真实姓名，来访者扮演者讲述的是剧本中的烦恼，而不是自己真实的烦恼。尽管如此，文本中的人名仍替换成了标签（见[匿名化](hf/KokoroChat-M3/README_zh.md#-匿名化)）。每个文件和字段的说明见[数据卡](hf/KokoroChat-M3/README_zh.md)。

## 🔄 数据的收集方法

<p align="center">
  <img src="assets/data_collection.png" alt="数据收集流程：剧本构建、参与者与匹配、多会话角色扮演、会话后评价" width="900">
</p>

1. **剧本**：从 KokoroChat 的 6,589 段对话中筛选，用 LLM 起草了 309 份剧本；角色扮演者选中的 45 份经过了专家审核。
2. **参与者与匹配**：角色扮演者选择一个剧本，咨询师根据日程接手；三次会话都是同一对。
3. **多会话角色扮演**：每次会话是 40–50 分钟的视频通话，进行录像，并按说话人分别转录。
4. **评价**：每次会话后，来访者回看录像进行时刻评分，双方都填写问卷。

收集用的 Web 系统已在 [`collection_system/`](collection_system/README_zh.md) 开源。

## 📥 数据获取

本数据集通过 Hugging Face 🤗 的两个仓库发布：

| 内容 | 位置 | 获取方式 |
|---|---|---|
| 转录文本（逐字版、清理版）及翻译、时刻评分、问卷、会话回顾、场景、参与者属性 | [🤗 ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)，或本 GitHub 仓库的 [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) | 公开（已去除可识别个人身份的信息） |
| 视频和音频 | [🤗 ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | 需申请 |

如需使用视频和音频，请登录 Hugging Face，在 [KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) 页面提交使用申请表。作者会逐一审核申请，并依据数据使用协议提供数据。请使用所在机构的邮箱认真填写申请表；无法确认身份和所属机构的申请将被拒绝。如果因填写信息有误而被拒绝，请发邮件给第一作者（qizhiyang1@gmail.com），并附上您的 Hugging Face 用户名。

### 本仓库的内容

| 文件夹 | 内容 |
|---|---|
| [`collection_system/`](collection_system/) | 数据收集系统的源代码 |
| [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) | 与 Hugging Face 文本仓库相同的内容（数据卡和数据文件） |
| [`hf/KokoroChat-M3-Video/`](hf/KokoroChat-M3-Video/) | 音视频仓库的数据卡和数据使用协议（视频和音频文件只在 Hugging Face 上） |
| [`evaluation/`](evaluation/) | 评估时间点评分预测的脚本（论文中的指标和两个基线） |
| [`prompts/`](prompts/) | 生成清理版和翻译时使用的提示词 |
| `assets/` | 本 README 使用的图片 |

`hf/` 下的文件夹会自动同步到 Hugging Face，内容与 Hugging Face 上相同。

## 📏 评估

论文中的基准任务是：预测 `moment_ratings.jsonl` 中每个时间点上来访者的六项评分（`a1`–`a3`、`b1`–`b3`，−3 到 +3）。

**数据划分**：`hf/KokoroChat-M3/data/folds.json` 给出了论文所用的、按咨询师划分的三折交叉验证（每折 5–6 位咨询师、15 位来访者、45 次会谈）。同一位咨询师的所有会谈都在同一折，每位来访者只有一位咨询师，因此测试会谈的来访者和咨询师都不会出现在训练数据里。测试第 *k* 折时，用另外两折训练；如需早停或选择模型，把第 (*k* + 1) mod 3 折中 `dev_counselor` 的会谈从训练数据中留出来使用。

**指标**：
- **会谈内 Spearman 相关 ρ<sub>w</sub>**（主要指标）：对每次会谈的每个项目，计算 20 个时间点上预测评分与实际评分的 Spearman 相关，先在六个项目上取平均，再在各次会谈上取平均。它衡量的是模型能否分辨来访者在哪些时刻感觉更好、哪些时刻感觉更差。某次会谈内的预测为常数时记 ρ = 0；某个项目的实际评分在该次会谈中为常数时，跳过这一“会谈–项目”组合。
- **去趋势后的 ρ<sub>w</sub>**：A 类评分往往随会谈进行而上升，模型只要跟着这个趋势预测，就能得到正的 ρ<sub>w</sub>。因此在每次会谈内，先从预测值和实际评分中都去掉随时间（`time_sec`）的线性趋势，再计算 ρ<sub>w</sub>。
- **MAE**：原始量表上的平均绝对误差，它还能反映模型对每位来访者整体水平的估计是否准确。

[`evaluation/evaluate.py`](evaluation/evaluate.py) 根据预测文件计算这些指标，也能生成两个交叉验证的基线（需要 Python 的 numpy 和 scipy，基线还需要 scikit-learn）。没有预测的时间点按 0 计算。`--compare` 和论文一样，按会谈做配对的 Wilcoxon 符号秩检验。

```bash
python evaluate.py --data hf/KokoroChat-M3/data --pred predictions.jsonl   # 每行一个时间点：session_id, utterance_id, a1 … b3
python evaluate.py --data hf/KokoroChat-M3/data --baseline position --out position.jsonl
```

| 基线（全部 135 次会谈） | ρ<sub>w</sub> | 去趋势后的 ρ<sub>w</sub> | MAE |
|---|---|---|---|
| 训练折的平均值 | .000 | .000 | 1.149 |
| 位置（会谈内的相对时间，岭回归） | .204 | .000 | 1.141 |

## 💬 疑问

如有任何问题，欢迎在 GitHub 的 [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) 或 Hugging Face 的 [Discussions](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions) 中提问，也可以直接联系第一作者 [Zhiyang Qi](https://zhiyangqi.github.io/)。

## 📜 许可

| 内容 | 许可 |
|---|---|
| 转录文本（逐字版、清理版）及翻译、时刻评分、问卷、会话回顾、场景、参与者属性 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| 视频和音频 | [KokoroChat-M³ 视频与音频数据使用协议](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE_zh.md)（以[英文版](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md)为准；需申请） |
| 数据收集系统（`collection_system/`） | [MIT](collection_system/LICENSE) |

<a id="citation"></a>

## 📝 引用

如果使用本数据集，请引用我们的论文，以及作为角色扮演场景来源的 KokoroChat：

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
