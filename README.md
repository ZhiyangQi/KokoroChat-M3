<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<p align="center"><b>English</b> | <a href="README_ja.md">日本語</a> | <a href="README_zh.md">中文</a></p>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Hugging Face Dataset](https://img.shields.io/badge/HuggingFace🤗-Dataset-ffcc66)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3)
[![Hugging Face Audio & Video](https://img.shields.io/badge/HuggingFace🤗-Audio%20%26%20Video-66ccff)](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37320-b31b1b)](https://arxiv.org/abs/2612.37320)

# KokoroChat-M³

**A Multimodal, Multi-Session Japanese Role-Playing Counseling Dataset with Moment-Level Client Feedback**

## 🌟 Overview

KokoroChat-M³ is a dataset of Japanese psychological counseling sessions held over online video calls. In each session, a certified counselor talks with a role-player who plays a client described in a scenario sheet. The same counselor and client meet three times, about a week apart, so each case follows one client's concern across sessions. After every session, the client replays the recording and rates, at about 20 moments, how they felt and how the counselor's words landed.

<p align="center">
  <img src="assets/teaser.png" alt="One case of KokoroChat-M³: three sessions, each with video and audio, a transcript, and the client's moment-level feedback" width="560">
</p>
<p align="center"><sub><b>One case across three sessions</b> (illustrative example). Each session has video and audio of both people, a time-aligned transcript, and the client's ratings at 20 moments: in each heatmap, the top three rows are the client's own state and the bottom three are their reaction to the counselor's utterance.</sub></p>

**Key features**

- **Real counselors, role-played clients.** 16 certified counselors (6–26 years of experience, 11.8 years on average) and 45 role-players. The scenarios are drawn from [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) and were reviewed by an expert; the role-players had no scripted lines.
- **Multi-session.** Three sessions per case, about a week apart, with new events in the client's life in between. Before sessions 2 and 3, the client read an LLM summary of the last session, and the counselor reread their own notes.
- **Multimodal.** Video, audio, and a Japanese transcript with a timestamp for every utterance, in a verbatim and a cleaned version, plus machine translations into seven languages.
- **Moment-level client feedback.** For each session, the client rated 10 evenly spaced moments and 10 moments of their own choosing on six items (−3 to +3), and both people answered a questionnaire.

## 📦 What's in the dataset

| Data | What it is | Size |
|---|---|---|
| Transcripts | Time-aligned utterances of the counselor and the client, verbatim and cleaned (fillers removed and speech-recognition errors corrected by GPT-6.2 Sol) | 135 sessions (1st: 45, 2nd: 45, 3rd: 45), 106.1 h (47.2 min per session on average), 59,570 utterances (441 per session) |
| Translations | Machine translations of the cleaned transcripts into English, Chinese, Korean, Spanish, French, German and Hindi, by GPT-6.2 Sol | 135 sessions × 7 languages |
| Moment-level ratings | The client's state (mood, tension, willingness to talk) and reaction to the counselor's utterance (accuracy, emotional impact, ease of responding), −3 to +3 | 2,700 ratings (about 20 per session) |
| Post-session questionnaires | Client: 17 items and a free comment. Counselor: predicted client evaluation, session notes, and quality of the role-play | 135 + 135 |
| Session recaps | The summary of the previous session that the client read before sessions 2 and 3 | 90 |
| Scenarios | The persona sheets the clients played, including what happens before sessions 2 and 3 | 45 |
| Participants | Gender and age band; counselors' experience and qualifications | 45 clients, 16 counselors |
| Video and audio | Each participant's video and audio, and a side-by-side video of both | 135 sessions, on application |

Everything except the video and audio is open. Given the role-play design and the privacy of counseling, participants were asked not to use their real names, and the clients talked about the concern in their scenario rather than their own. Even so, names in the text were replaced with tags ([De-identification](hf/KokoroChat-M3/README.md#-de-identification)). The [dataset card](hf/KokoroChat-M3/README.md) describes every file and field.

## 🔄 How the data was collected

<p align="center">
  <img src="assets/data_collection.png" alt="Data collection: scenario construction, participants and matching, multi-session role-play, post-session evaluation" width="900">
</p>

1. **Scenarios.** After filtering the 6,589 KokoroChat dialogues, 309 scenario sheets were drafted with an LLM. The 45 that the role-players picked were reviewed by an expert.
2. **Participants and matching.** Each role-player picked one scenario, and a counselor took them on based on their schedules. The pair stayed the same for all three sessions.
3. **Multi-session role-play.** Each session was a 40–50 minute video call, recorded and transcribed per speaker.
4. **Evaluation.** After each session, the client replayed the recording to give moment-level feedback, and both people answered a questionnaire.

The web system used for the collection is open source: see [`collection_system/`](collection_system/README.md).

## 📥 Data Access

The dataset is distributed on Hugging Face 🤗 in two repositories:

| Part | Where | Access |
|---|---|---|
| Transcripts (verbatim and cleaned) and translations, moment-level ratings, questionnaires, session recaps, scenarios, participant attributes | [🤗 ZhiyangQi/KokoroChat-M3](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3), or [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) in this GitHub repository | Open (de-identified) |
| Video and audio | [🤗 ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | On application |

To use the video and audio, sign in to Hugging Face and submit the access request form on the [KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) page. The authors review each request, and the data are provided under a data use agreement. Please fill in the form carefully, using your institutional email address; requests whose identity and affiliation we cannot verify will be rejected. If your request is rejected because of a mistake in the form, please email the first author (qizhiyang1@gmail.com) with your Hugging Face username.

### This repository

| Folder | Contents |
|---|---|
| [`collection_system/`](collection_system/) | Source code of the data collection system |
| [`hf/KokoroChat-M3/`](hf/KokoroChat-M3/) | Same as the text repository on Hugging Face: dataset card and data files |
| [`hf/KokoroChat-M3-Video/`](hf/KokoroChat-M3-Video/) | Dataset card and data use agreement of the audio/video repository (the video and audio files are on Hugging Face only) |
| [`evaluation/`](evaluation/) | Evaluation script for predicting the moment-level ratings (the paper's metrics and two baselines) |
| [`prompts/`](prompts/) | Prompts used to make the cleaned transcripts and the translations |
| `assets/` | Images used in this README |

The `hf/` folders are copied to Hugging Face automatically, so their contents are the same as on Hugging Face.

## 📏 Evaluation

The benchmark task in the paper is to predict the client's six ratings (`a1`–`a3`, `b1`–`b3`, −3 to +3) at each moment in `moment_ratings.jsonl`.

**Split.** `hf/KokoroChat-M3/data/folds.json` gives the 3-fold cross-validation split by counselor used in the paper (5–6 counselors, 15 clients and 45 sessions per fold). All sessions of a counselor are in the same fold, and each client has one counselor, so no client or counselor of a test session appears in the training data. To test fold *k*, train on the other two folds; for early stopping or model selection, hold out the sessions of the `dev_counselor` of fold (*k* + 1) mod 3.

**Metrics.**
- **Within-session Spearman ρ<sub>w</sub>** (main metric): for each session and item, Spearman's ρ between the predicted and the actual ratings at the session's 20 moments, averaged over the six items and then over sessions. It measures whether a model can tell the moments when the client felt better from those when they felt worse. A constant prediction within a session gets ρ = 0; a session–item pair whose actual ratings are constant is skipped.
- **Detrended ρ<sub>w</sub>**: the A ratings tend to rise during a session, so a model can get a positive ρ<sub>w</sub> just by following this trend. Within each session, the linear trend over time (`time_sec`) is removed from both the predicted and the actual ratings before ρ<sub>w</sub> is computed.
- **MAE** on the original scale, which also reflects whether a model gets each client's overall level right.

[`evaluation/evaluate.py`](evaluation/evaluate.py) computes these metrics from a predictions file and makes two cross-validated baselines (Python with numpy and scipy; the baselines also need scikit-learn). Moments without a prediction count as 0. `--compare` runs a paired Wilcoxon signed-rank test over sessions, as in the paper.

```bash
python evaluate.py --data hf/KokoroChat-M3/data --pred predictions.jsonl   # one line per moment: session_id, utterance_id, a1 … b3
python evaluate.py --data hf/KokoroChat-M3/data --baseline position --out position.jsonl
```

| Baseline (all 135 sessions) | ρ<sub>w</sub> | Detrended ρ<sub>w</sub> | MAE |
|---|---|---|---|
| Mean of the training folds | .000 | .000 | 1.149 |
| Position (relative time in the session, ridge regression) | .204 | .000 | 1.141 |

## 💬 Questions

If you have any questions, please open an [issue on GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/issues) or a [discussion on Hugging Face](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions), or feel free to contact the first author, [Zhiyang Qi](https://zhiyangqi.github.io/).

## 📜 License

| Part | License |
|---|---|
| Transcripts (verbatim and cleaned) and translations, moment-level ratings, questionnaires, session recaps, scenarios, participant attributes | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Video and audio | [KokoroChat-M³ Audio and Video Data Use Agreement](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video/blob/main/LICENSE.md) (access on application) |
| Data collection system (`collection_system/`) | [MIT](collection_system/LICENSE) |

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
