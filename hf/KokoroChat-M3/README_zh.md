
<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

[English](README.md) | [日本語](README_ja.md) | **中文**

</div>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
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

## 📦 本仓库的内容

| 文件 | 每行是 | 内容 |
|---|---|---|
| `data/dialogues.jsonl` | 一场会话 | 咨询师和来访者带时间戳的转录（逐字版 `text` 和清理版 `text_clean`） |
| `data/translations/<lang>.jsonl` | 一场会话 | `text_clean` 的 `en`、`zh`、`ko`、`es`、`fr`、`de`、`hi` 机器翻译 |
| `data/moment_ratings.jsonl` | 一条评分 | 来访者在每场会话约 20 个时刻的评分 |
| `data/client_questionnaire.jsonl` | 一场会话 | 来访者的会话后问卷 |
| `data/counselor_questionnaire.jsonl` | 一场会话 | 咨询师的会话后问卷和会话记录 |
| `data/recaps.jsonl` | 一份回顾 | 来访者在下一次会话前读到的上次会话摘要 |
| `data/scenarios.jsonl` | 一个剧本 | 发给来访者的角色扮演剧本 |
| `data/scenario_common_rules.txt` | – | 所有剧本共通的规则和事前准备（日语） |
| `data/participants.jsonl` | 一位参与者 | 性别、年龄段，以及咨询师的从业年数和资格 |
| `data/folds.json` | – | 论文所用的按咨询师划分的交叉验证（三折），见“评估” |

视频和音频在另一个仓库 [KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)，需申请。

文件之间通过 `session_id`（例如 `C01-S1` ＝ 个案 C01 的第1次）、`utterance_id`、`scenario_id`、`client_id`、`counselor_id` 对应。除翻译外，文本都是日语。带有 `session_id` 的文件都同时带有 `counselor_id`；来访者 ID 就是 `session_id` 中连字符之前的部分。

```python
from datasets import load_dataset

dialogues = load_dataset("ZhiyangQi/KokoroChat-M3", "dialogues", split="train")
ratings = load_dataset("ZhiyangQi/KokoroChat-M3", "moment_ratings", split="train")
english = load_dataset("ZhiyangQi/KokoroChat-M3", "translations_en", split="train")
```

## 📊 统计

以下是全部 135 场会话的数据。

| | |
|---|---|
| 参与者 | 来访者扮演者 45 人，咨询师 16 人 |
| 个案（一位来访者与一位咨询师） | 45 |
| 会话 | 135（第1次 45、第2次 45、第3次 45） |
| 总时长 | 106.1 小时 |
| 每场会话时长 | 平均 47.2 分钟（29.7–57.0 分钟） |
| 发话 | 共 59,570 条，每场平均 441 条 |
| 时刻评分 | 2,700 个，每场约 20 个 |

## 🔄 数据的收集方法

<p align="center">
  <img src="assets/data_collection.png" alt="数据收集流程：剧本构建、参与者与匹配、多会话角色扮演、会话后评价" width="900">
</p>

1. **剧本**：从 KokoroChat 的 6,589 段对话中筛选，用 LLM 起草了 309 份剧本；角色扮演者选中的 45 份经过了专家审核。
2. **参与者与匹配**：角色扮演者选择一个剧本，咨询师根据日程接手；三次会话都是同一对。
3. **多会话角色扮演**：每次会话是 40–50 分钟的视频通话，进行录像，并按说话人分别转录。
4. **评价**：每次会话后，来访者回看录像进行时刻评分，双方都填写问卷。

收集用的 Web 系统已在 [`collection_system/`](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/collection_system) 开源。

## 🗂️ 数据字段

### `dialogues.jsonl`

| 字段 | 说明 |
|---|---|
| `session_id` | 会话 ID（例如 `C01-S1`） |
| `case_id` | 同一位来访者、咨询师和剧本的一系列会话 |
| `session_no` | 1、2 或 3 |
| `client_id`, `counselor_id` | 参与者 ID（见 `participants.jsonl`） |
| `scenario_id` | 来访者扮演的剧本（见 `scenarios.jsonl`） |
| `duration_sec` | 录像时长 |
| `utterances[].id` | 会话内的发话 ID |
| `utterances[].speaker` | `counselor` 或 `client` |
| `utterances[].start`, `.end` | 从录像开始算起的时间（秒） |
| `utterances[].is_backchannel` | 对方说话时插入的简短附和（うん、はい 等）为 `true`，不打断对方的话轮 |
| `utterances[].text` | 逐字版转录 |
| `utterances[].text_clean` | 清理版（删去填充词、附和与口误，并改正语音识别错误） |
| `utterances[].clean_fixes` | `text_clean` 中的改正（`{"from", "to"}` 列表） |

**转录的两个版本。** `text` 是包含填充词和附和的逐字版。`text_clean`（清理版）保留所有发话和 ID，删除填充词（えっと、あの、まあ 等）、附和词（うん、ええ 等）和口误（说到一半放弃的词、紧接着的重复），并根据上下文改正语音识别错误（听错的词、汉字转换错误、助词错误等），每处改正都记录在 `clean_fixes` 中。回答对方时句首的「そうですね」保留一个，句中插入的删除。只有附和的发话为空字符串，但在对方说完 20 字以上的发话之后（不重叠）才说的附和，保留一个词（例：うんうんうん → うん）。清理版由 GPT-6.2 Sol（OpenAI Batch API，reasoning effort medium）生成，并经过自动检查：还原记录的改正、忽略标点后必须是逐字版的子序列，且所有人名标签都保留。没通过检查的发话带上前后文重做了一次，仍未通过的 30 条（0.1%）保留逐字版文本。非附和发话总体删除了 16.4% 的字符（不计标点），共改正 3,300 处。提示词见 [GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts)。

### `translations/<lang>.jsonl`

清理版（`text_clean`）的机器翻译，每种语言一个文件：`en`（英语）、`zh`（简体中文）、`ko`（韩语）、`es`（西班牙语）、`fr`（法语）、`de`（德语）、`hi`（印地语）。135 场会话全部已翻译。

| 字段 | 说明 |
|---|---|
| `session_id` | 会话 ID |
| `counselor_id` | 咨询师 ID |
| `language` | 语言代码 |
| `utterances[].id` | 发话 ID（与 `dialogues.jsonl` 相同） |
| `utterances[].text` | 该发话 `text_clean` 的译文 |

只翻译了不是附和、且 `text_clean` 不为空的发话。每场会话整体翻译，并提供了咨询师和来访者的性别（GPT-6.2 Sol，OpenAI Batch API，reasoning effort low）。人名标签原样保留；但咨询师用名字称呼来访者的地方（`[NAME_n]さん`），为了符合各语言的习惯，有时译成"你/您"一类的第二人称；反过来，原文是「あなた」或省略主语的地方，有些译文（主要是韩语）用了来访者的名字标签。中文、韩语和印地语译文中保留为日文字符的宠物名、混入的一个假名，以及印地语译文中残留的几个日语词，已手动改正。提示词和各语言的要求见 [GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts)。

### `moment_ratings.jsonl`

每场会话结束后，来访者回看录像，评价了其中约 20 个时刻：系统大致等间隔选出的 10 个时刻（`fixed`），以及来访者自己选的最多 10 个时刻（`self_selected`）。每个时刻都是咨询师某句发话的结束点。

| 字段 | 说明 |
|---|---|
| `session_id`, `utterance_id` | 该时刻之前的那句咨询师发话 |
| `counselor_id` | 咨询师 ID |
| `time_sec` | 时刻（该发话的结束时间） |
| `type` | `fixed` 或 `self_selected` |
| `a1`–`a3` | 该时刻来访者自身的状态（−3～+3） |
| `b1`–`b3` | 来访者对这句咨询师发话的反应（−3～+3） |
| `reasons` | 选择该时刻的理由（仅 `self_selected`，可多选） |
| `reason_other`, `comment` | 自由记述（可选） |

| 项目 | 日语原文 | −3 | +3 |
|---|---|---|---|
| `a1` 心情 | 気持ちの状態 | 难受、痛苦（つらい・苦しい） | 轻松、平静（楽・落ち着いている） |
| `a2` 紧张程度 | 緊張の程度 | 紧张、戒备（緊張・身構えている） | 放松（リラックスしている） |
| `a3` 说话意愿 | 話す意欲 | 犹豫要不要说（話すのをためらう） | 想多说（もっと話したい） |
| `b1` 措辞准确度 | 言葉の的確さ | 有偏差（ずれていた） | 符合我的感受（自分の気持ちに合っていた） |
| `b2` 对心情的影响 | 気持ちへの影響 | 心情变沉重（気持ちが重くなった） | 心情变轻松（気持ちが軽くなった） |
| `b3` 回应难易度 | 応答のしやすさ | 难以回答（答えにくかった） | 容易回答（答えやすかった） |

`reasons`：`understood`（感到被理解，わかってもらえたと感じた）、`helpful`（有帮助、有所领悟，役に立った・気づきがあった）、`relieved`（心情变轻松，気持ちが楽になった）、`hurt`（心情变难受，気持ちがつらくなった）、`misunderstood`（感到没被理解，わかってもらえていないと感じた）、`awkward`（变得难以开口、感到别扭，話しにくくなった・違和感があった）、`other`（其他，その他）。

### `client_questionnaire.jsonl`

每行是一场会话，含 `session_id` 和 `counselor_id`。量表：0 完全没有（全くない）、1 几乎没有（ほとんどない）、2 有一点（少し）、3 在一定程度上（ある程度）、4 相当（かなり）、5 非常（非常に）。只在部分会话中询问的项目，在其他会话中为 `null`。

| 项目 | 日语原文 | 中文 |
|---|---|---|
| `q1` | 聴いてもらえた、わかってもらえたと感じた | 感到被倾听、被理解 |
| `q2` | 尊重されたと感じた | 感到被尊重 |
| `q3` | 新しい気づきや体験があった | 有新的领悟或体验 |
| `q4` | 希望や期待を感じられた | 感受到希望或期待 |
| `q5` | 取り組みたかったことを扱えた | 处理了我想处理的事情 |
| `q6` | 一緒に考えながら取り組めた | 能一起思考、一起推进 |
| `q7` | やりとりのリズムがあっていた | 交流的节奏合适 |
| `q8` | 居心地のよいやりとりだった | 交流让人感到舒服 |
| `q9` | 全体として適切でよかった | 整体来说恰当、良好 |
| `q10` | 今回の相談は価値があった | 这次咨询有价值 |
| `q11` | 今後もこのカウンセラーに相談したい | 今后还想找这位咨询师咨询 |
| `q12` | 前回話したことを踏まえて話してもらえたと感じた | 感到咨询师结合了上次谈的内容（第2、3次） |
| `q13` | 役になりきって話すことができた | 能够完全进入角色来谈 |
| `q14` | カウンセラーの表情で、話しやすくなった | 咨询师的表情让我更容易开口 |
| `q15` | カウンセラーの声のトーンが心地よかった | 咨询师的语调让人舒服 |
| `q16` | うなずきや相づちから、話についてきてくれていると感じた | 从点头和附和中感到咨询师在跟着我的话 |
| `q17` | 沈黙や間（ま）があっても、急かされずに話せた | 即使有沉默或停顿，也能不被催促地说下去 |
| `impression` | 印象に残ったこと（自由記述・任意） | 印象深刻的事（自由记述，可选） |

### `counselor_questionnaire.jsonl`

每行是一场会话，含 `session_id` 和 `counselor_id`。`a1`–`a5`：咨询师对来访者评价的推测（同样是 0～5 量表）。`c1`–`c5`：会话记录（自由记述）。`d1`–`d3`：角色扮演的质量。

| 项目 | 日语原文 | 中文 |
|---|---|---|
| `a1` | クライエントは、聴いてもらえた・わかってもらえたと感じていた | 来访者感到被倾听、被理解（对应 `q1`） |
| `a2` | クライエントに新しい気づきや体験があった | 来访者有新的领悟或体验（对应 `q3`） |
| `a3` | クライエントは、一緒に考えながら取り組めたと感じていた | 来访者感到能一起思考、一起推进（对应 `q6`） |
| `a4` | クライエントにとって、今回の相談は価値があった | 这次咨询对来访者有价值（对应 `q10`） |
| `a5` | クライエントは、今後もこのカウンセラーに相談したいと思っている | 来访者今后还想找这位咨询师咨询（对应 `q11`） |
| `c1` | 今回新たにわかった重要なこと | 这次新了解到的重要信息 |
| `c2` | クライエントの主訴・目標についての現時点での理解 | 目前对来访者主诉和目标的理解 |
| `c3` | 前回の未解決事項のうち、今回扱えた・解決したこと | 上次未解决的事项中，这次处理或解决了的（第2、3次） |
| `c4` | 未解決の事項 | 未解决的事项 |
| `c5` | 次回確認したいこと・扱いたいこと | 下次想确认或处理的事（第1、2次） |
| `d1` | クライエント役の話し方は自然で、実際の相談に近かった | 来访者的说话方式自然，接近真实咨询（0～5） |
| `d2` | クライエント役の設定や状態は、前回から一貫していた | 来访者的设定和状态与上次一致（0～5，第2、3次） |
| `d3` | 不自然だった点（任意） | 不自然的地方（自由记述，可选） |

### `scenarios.jsonl`

每位来访者在所有会话中扮演同一个剧本。剧本是以 [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) 的对话为基础、用 LLM 生成的。`kokorochat_source` 是作为来源的 KokoroChat 对话。

| 字段 | 说明 |
|---|---|
| `scenario_id`, `title`, `intro` | ID、标题、一句话简介 |
| `age`, `age_band`, `occupation` | 角色的年龄、年龄段、职业 |
| `gender`, `gender_label`, `gender_flexible` | KokoroChat 原来访者的性别、向参与者展示的性别、能否由其他性别扮演 |
| `topic`, `topic_sub` | 话题类别（沿用 KokoroChat 的分类）和细分话题 |
| `sheet` | 剧本内容：`profile`（人物）、`reason`（咨询原因）、`history`（经过）、`feelings`（心情）、`session2`・`session3`（上次以来发生的事和要谈的内容）、`prep`（第1次之前要想好的问题） |
| `kokorochat_source` | 来源的 KokoroChat 对话 |

### `participants.jsonl`

`participant_id`（`K…` 咨询师，`C…` 来访者）、`role`，以及本人填写的 `gender`（性别）和 `age_band`（年龄段）。咨询师另有 `experience_years`（咨询从业年数）和 `qualifications`（资格），来访者这两项为 `null`。

### `recaps.jsonl`

第2次和第3次会话前，来访者会读到「前回のふりかえり」（上次会话回顾）。它由 LLM（GPT-6.2 Sol）以来访者所扮演的人物为对象总结上次会话，只写实际谈到的内容，分为四个标题：上次谈到的情况和事件、上次谈到的心情、和咨询师讨论或决定的事、留到下次的话题。摘要未经编辑直接展示，页面上注明由 AI 生成、仅供参考。摘要下方，所有来访者都会看到同样的三个问题（不在系统中作答）：上次咨询后约一周，人物的情况或心情是否有变化（前回の相談から約1週間、人物の状況や気持ちに変化はありましたか）；上次咨询后，人物有哪些感受和想法（前回の相談のあと、人物はどんなことを感じたり考えたりしていましたか）；这次人物最想谈什么（今回、人物がいちばん話したいことは何ですか）。咨询师看不到这些摘要，会话前看到的是自己写的之前几次的记录（`counselor_questionnaire.jsonl` 的 `c1`–`c5`）。

| 字段 | 说明 |
|---|---|
| `session_id` | 被总结的会话 |
| `counselor_id` | 咨询师 ID |
| `shown_before` | 在哪一次会话前展示 |
| `model` | 撰写摘要的模型 |
| `text` | 摘要 |

## 📏 评估

论文中的基准任务是：预测 `moment_ratings.jsonl` 中每个时间点上来访者的六项评分（`a1`–`a3`、`b1`–`b3`，−3 到 +3）。

**数据划分**：`data/folds.json` 给出了论文所用的、按咨询师划分的三折交叉验证（每折 5–6 位咨询师、15 位来访者、45 次会谈）。同一位咨询师的所有会谈都在同一折，每位来访者只有一位咨询师，因此测试会谈的来访者和咨询师都不会出现在训练数据里。测试第 *k* 折时，用另外两折训练；如需早停或选择模型，把第 (*k* + 1) mod 3 折中 `dev_counselor` 的会谈从训练数据中留出来使用。

**指标**：
- **会谈内 Spearman 相关 ρ<sub>w</sub>**（主要指标）：对每次会谈的每个项目，计算 20 个时间点上预测评分与实际评分的 Spearman 相关，先在六个项目上取平均，再在各次会谈上取平均。它衡量的是模型能否分辨来访者在哪些时刻感觉更好、哪些时刻感觉更差。某次会谈内的预测为常数时记 ρ = 0；某个项目的实际评分在该次会谈中为常数时，跳过这一“会谈–项目”组合。
- **去趋势后的 ρ<sub>w</sub>**：A 类评分往往随会谈进行而上升，模型只要跟着这个趋势预测，就能得到正的 ρ<sub>w</sub>。因此在每次会谈内，先从预测值和实际评分中都去掉随时间（`time_sec`）的线性趋势，再计算 ρ<sub>w</sub>。
- **MAE**：原始量表上的平均绝对误差，它还能反映模型对每位来访者整体水平的估计是否准确。

[`evaluation/evaluate.py`](https://github.com/ZhiyangQi/KokoroChat-M3/blob/main/evaluation/evaluate.py) 根据预测文件计算这些指标，也能生成两个交叉验证的基线（需要 Python 的 numpy 和 scipy，基线还需要 scikit-learn）。没有预测的时间点按 0 计算。`--compare` 和论文一样，按会谈做配对的 Wilcoxon 符号秩检验。

```bash
python evaluate.py --data data --pred predictions.jsonl   # 每行一个时间点：session_id, utterance_id, a1 … b3
python evaluate.py --data data --baseline position --out position.jsonl
```

| 基线（全部 135 次会谈） | ρ<sub>w</sub> | 去趋势后的 ρ<sub>w</sub> | MAE |
|---|---|---|---|
| 训练折的平均值 | .000 | .000 | 1.149 |
| 位置（会谈内的相对时间，岭回归） | .204 | .000 | 1.141 |

## 🔒 匿名化

考虑到角色扮演的性质以及心理咨询的隐私保护，我们要求参与者不使用真实姓名，来访者扮演者讲述的是剧本中的烦恼，而不是自己真实的烦恼（也要求他们不提及自身的真实经历和真实人物的名字，见 `scenario_common_rules.txt`）。尽管如此，我们仍对文本做了以下匿名化处理。

- 人名替换为 `[NAME_1]`、`[NAME_2]` …，包括参与者的真实姓名、来访者在角色扮演中使用的名字，以及谈话中提到的人。在同一个个案中，同一个人在所有文件里使用同一个编号。
- 地名保留。不指人的名字（宠物、角色、作品等）也保留。
- 问卷和评分中的自由记述、会话回顾也用同样的方法匿名化。
- 参与者信息只有性别和年龄段（咨询师另有从业年数和资格），不包含任何日期。
- 翻译基于匿名化后的文本，包含同样的标签。

## 📥 数据获取

| 内容 | 位置 | 获取方式 |
|---|---|---|
| 转录文本（逐字版、清理版）及翻译、时刻评分、问卷、会话回顾、剧本、参与者属性 | 本仓库 | 公开 |
| 视频和音频 | [ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | 需申请 |

代码与最新信息：[GitHub](https://github.com/ZhiyangQi/KokoroChat-M3)

## 💬 疑问

如有任何问题，欢迎在本仓库的 [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions) 页面或 GitHub 的 [Issues](https://github.com/ZhiyangQi/KokoroChat-M3/issues) 中提问，也可以直接联系第一作者 [Zhiyang Qi](https://zhiyangqi.github.io/)。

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
