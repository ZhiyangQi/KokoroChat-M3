---
license: cc-by-4.0
language:
- ja
- en
- zh
- ko
- es
- fr
- de
pretty_name: KokoroChat-M³
tags:
- counseling
- psychological-counseling
- dialogue
- multimodal
- multi-session
- japanese
configs:
- config_name: dialogues
  data_files: data/dialogues.jsonl
  default: true
- config_name: moment_ratings
  data_files: data/moment_ratings.jsonl
- config_name: client_questionnaire
  data_files: data/client_questionnaire.jsonl
- config_name: counselor_questionnaire
  data_files: data/counselor_questionnaire.jsonl
- config_name: scenarios
  data_files: data/scenarios.jsonl
- config_name: participants
  data_files: data/participants.jsonl
- config_name: recaps
  data_files: data/recaps.jsonl
- config_name: translations_en
  data_files: data/translations/en.jsonl
- config_name: translations_zh
  data_files: data/translations/zh.jsonl
- config_name: translations_ko
  data_files: data/translations/ko.jsonl
- config_name: translations_es
  data_files: data/translations/es.jsonl
- config_name: translations_fr
  data_files: data/translations/fr.jsonl
- config_name: translations_de
  data_files: data/translations/de.jsonl
- config_name: translations_hi
  data_files: data/translations/hi.jsonl
---

<p align="center">
  <img src="assets/kokorochat-m3-banner.png" alt="KokoroChat-M³" width="600">
</p>
<div align="center">

**English** | [日本語](README_ja.md) | [中文](README_zh.md)

</div>

[![CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/ZhiyangQi/KokoroChat-M3)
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

## 📦 What's in this repository

| File | One line is | What it is |
|---|---|---|
| `data/dialogues.jsonl` | a session | Time-aligned transcript of the counselor and the client, verbatim (`text`) and cleaned (`text_clean`) |
| `data/translations/<lang>.jsonl` | a session | Machine translation of `text_clean` into `en`, `zh`, `ko`, `es`, `fr`, `de` or `hi` |
| `data/moment_ratings.jsonl` | a rating | The client's ratings at about 20 moments per session |
| `data/client_questionnaire.jsonl` | a session | Client's post-session questionnaire |
| `data/counselor_questionnaire.jsonl` | a session | Counselor's post-session questionnaire and session notes |
| `data/recaps.jsonl` | a recap | Summary of a session that the client read before the next session |
| `data/scenarios.jsonl` | a scenario | Role-play scenario sheets given to the clients |
| `data/scenario_common_rules.txt` | – | Rules and preparation common to all scenarios (Japanese) |
| `data/participants.jsonl` | a participant | Gender and age band; counselors' experience and qualifications |
| `data/folds.json` | – | Cross-validation split by counselor (3 folds) used in the paper; see Evaluation |

The video and audio are in a separate repository, [KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video), available on application.

IDs link the files: `session_id` (e.g. `C01-S1` = case C01, 1st session), `utterance_id`, `scenario_id`, `client_id` and `counselor_id`. All text is in Japanese, except the translations. Every file with `session_id` also has `counselor_id`; the client ID is the part of `session_id` before the hyphen.

```python
from datasets import load_dataset

dialogues = load_dataset("ZhiyangQi/KokoroChat-M3", "dialogues", split="train")
ratings = load_dataset("ZhiyangQi/KokoroChat-M3", "moment_ratings", split="train")
english = load_dataset("ZhiyangQi/KokoroChat-M3", "translations_en", split="train")
```

## 📊 Statistics

For all 135 sessions.

| | |
|---|---|
| Participants | 45 clients (role-players), 16 counselors |
| Cases (one client with one counselor) | 45 |
| Sessions | 135 (1st: 45, 2nd: 45, 3rd: 45) |
| Total duration | 106.1 h |
| Length of a session | 47.2 min on average (29.7–57.0) |
| Utterances | 59,570 in total, 441 per session on average |
| Moment-level ratings | 2,700, about 20 per session |

## 🔄 How the data was collected

<p align="center">
  <img src="assets/data_collection.png" alt="Data collection: scenario construction, participants and matching, multi-session role-play, post-session evaluation" width="900">
</p>

1. **Scenarios.** After filtering the 6,589 KokoroChat dialogues, 309 scenario sheets were drafted with an LLM. The 45 that the role-players picked were reviewed by an expert.
2. **Participants and matching.** Each role-player picked one scenario, and a counselor took them on based on their schedules. The pair stayed the same for all three sessions.
3. **Multi-session role-play.** Each session was a 40–50 minute video call, recorded and transcribed per speaker.
4. **Evaluation.** After each session, the client replayed the recording to give moment-level feedback, and both people answered a questionnaire.

The web system used for the collection is open source: see [`collection_system/`](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/collection_system).

## 🗂️ Data fields

### `dialogues.jsonl`

| Field | Description |
|---|---|
| `session_id` | Session ID, e.g. `C01-S1` |
| `case_id` | One client with one counselor and one scenario across all their sessions |
| `session_no` | 1, 2 or 3 |
| `client_id`, `counselor_id` | Participant IDs (see `participants.jsonl`) |
| `scenario_id` | Scenario played by the client (see `scenarios.jsonl`) |
| `duration_sec` | Length of the recording |
| `utterances[].id` | Utterance ID within the session |
| `utterances[].speaker` | `counselor` or `client` |
| `utterances[].start`, `.end` | Time in seconds from the start of the recording |
| `utterances[].is_backchannel` | `true` for a short backchannel (e.g. うん, はい) given while the other person is speaking; it does not interrupt the other person's turn |
| `utterances[].text` | Verbatim transcript |
| `utterances[].text_clean` | The same text cleaned: fillers, backchannels and disfluencies removed, speech-recognition errors corrected |
| `utterances[].clean_fixes` | Corrections made in `text_clean`, as a list of `{"from", "to"}` |

**Two versions of the transcript.** `text` is the verbatim transcript, including fillers and backchannels. `text_clean` keeps every utterance and ID, deletes fillers (えっと, あの, まあ …), backchannel words (うん, ええ …) and disfluencies (abandoned fragments, immediate repetitions), and corrects speech-recognition errors from the context (mishearings, wrong kanji, wrong particles). Every correction is listed in `clean_fixes`. A 「そうですね」 that opens a reply is kept once; one inserted mid-sentence is deleted. Backchannel-only utterances are empty strings, except that when one comes after the other person has finished an utterance of 20 characters or more (not overlapping it), a single word is kept (e.g. うんうんうん → うん). `text_clean` was produced with GPT-6.2 Sol (OpenAI Batch API, reasoning effort medium) and checked automatically: after undoing the listed corrections and ignoring punctuation, each cleaned utterance must be a subsequence of the verbatim one, and every name tag must be kept. Utterances that failed the check were redone once with their context; the 30 that failed again (0.1%) keep their verbatim text. Overall, 16.4% of the characters (excluding punctuation) of non-backchannel utterances were removed, and 3,300 corrections were made. The prompt is in the [GitHub repository](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts).

### `translations/<lang>.jsonl`

Machine translations of `text_clean`, one file per language: `en` (English), `zh` (Simplified Chinese), `ko` (Korean), `es` (Spanish), `fr` (French), `de` (German) and `hi` (Hindi). All 135 sessions are translated.

| Field | Description |
|---|---|
| `session_id` | Session ID |
| `counselor_id` | Counselor ID |
| `language` | Language code |
| `utterances[].id` | Utterance ID, the same as in `dialogues.jsonl` |
| `utterances[].text` | Translation of that utterance's `text_clean` |

The utterances that are not backchannels and whose `text_clean` is not empty are translated. Each session was translated as a whole, with the genders of the counselor and the client given (GPT-6.2 Sol, OpenAI Batch API, reasoning effort low). Name tags are kept, except that where the counselor addresses the client by name (`[NAME_n]さん`), the translation may use "you" instead, and where the Japanese says あなた or leaves the person out, a translation (mostly Korean) may use the client's name tag, as is natural in each language. A pet's name left in Japanese script in the Chinese, Korean and Hindi translations, one stray kana, and a few Japanese words left in the Hindi translation were corrected by hand. The prompt and the instructions for each language are in the [GitHub repository](https://github.com/ZhiyangQi/KokoroChat-M3/tree/main/prompts).

### `moment_ratings.jsonl`

After each session, the client replayed the recording and rated about 20 moments of it: 10 moments chosen by the system at even intervals (`fixed`) and up to 10 moments the client chose (`self_selected`). Each moment is the end of a counselor utterance.

| Field | Description |
|---|---|
| `session_id`, `utterance_id` | The counselor utterance just before the moment |
| `counselor_id` | Counselor ID |
| `time_sec` | Time of the moment (end of that utterance) |
| `type` | `fixed` or `self_selected` |
| `a1`–`a3` | The client's own state at that moment, −3 to +3 |
| `b1`–`b3` | The client's reaction to that counselor utterance, −3 to +3 |
| `reasons` | Why the client chose the moment (`self_selected` only; one or more) |
| `reason_other`, `comment` | Free text (optional) |

| Item | Japanese | −3 | +3 |
|---|---|---|---|
| `a1` Mood | 気持ちの状態 | distressed (つらい・苦しい) | at ease (楽・落ち着いている) |
| `a2` Tension | 緊張の程度 | tense (緊張・身構えている) | relaxed (リラックスしている) |
| `a3` Willingness to talk | 話す意欲 | hesitant (話すのをためらう) | eager (もっと話したい) |
| `b1` Accuracy | 言葉の的確さ | off the mark (ずれていた) | matched my feelings (自分の気持ちに合っていた) |
| `b2` Emotional impact | 気持ちへの影響 | felt heavier (気持ちが重くなった) | felt lighter (気持ちが軽くなった) |
| `b3` Ease of responding | 応答のしやすさ | hard to answer (答えにくかった) | easy to answer (答えやすかった) |

`reasons`: `understood` (わかってもらえたと感じた), `helpful` (役に立った・気づきがあった), `relieved` (気持ちが楽になった), `hurt` (気持ちがつらくなった), `misunderstood` (わかってもらえていないと感じた), `awkward` (話しにくくなった・違和感があった), `other` (その他).

### `client_questionnaire.jsonl`

One line per session, with `session_id` and `counselor_id`. Scale items: 0 = not at all (全くない), 1 = hardly (ほとんどない), 2 = a little (少し), 3 = somewhat (ある程度), 4 = quite (かなり), 5 = very much (非常に). Items asked only in some sessions are `null` elsewhere.

| Item | Japanese | English |
|---|---|---|
| `q1` | 聴いてもらえた、わかってもらえたと感じた | I felt listened to and understood |
| `q2` | 尊重されたと感じた | I felt respected |
| `q3` | 新しい気づきや体験があった | I gained new insights or experiences |
| `q4` | 希望や期待を感じられた | I felt hope or positive expectations |
| `q5` | 取り組みたかったことを扱えた | We worked on what I wanted to work on |
| `q6` | 一緒に考えながら取り組めた | We worked on it by thinking together |
| `q7` | やりとりのリズムがあっていた | The rhythm of the conversation suited me |
| `q8` | 居心地のよいやりとりだった | The conversation felt comfortable |
| `q9` | 全体として適切でよかった | Overall, the session was appropriate and good |
| `q10` | 今回の相談は価値があった | This session was worthwhile |
| `q11` | 今後もこのカウンセラーに相談したい | I would like to consult this counselor again |
| `q12` | 前回話したことを踏まえて話してもらえたと感じた | The counselor built on what we talked about last time (sessions 2–3) |
| `q13` | 役になりきって話すことができた | I was able to stay in my role |
| `q14` | カウンセラーの表情で、話しやすくなった | The counselor's facial expressions made it easier to talk |
| `q15` | カウンセラーの声のトーンが心地よかった | The counselor's tone of voice was pleasant |
| `q16` | うなずきや相づちから、話についてきてくれていると感じた | Nods and backchannels showed that the counselor was following me |
| `q17` | 沈黙や間（ま）があっても、急かされずに話せた | Even with silences or pauses, I could talk without feeling rushed |
| `impression` | 印象に残ったこと（自由記述・任意） | What left an impression (free text, optional) |

### `counselor_questionnaire.jsonl`

One line per session, with `session_id` and `counselor_id`. `a1`–`a5`: the counselor's prediction of the client's evaluation (same 0–5 scale). `c1`–`c5`: session notes (free text). `d1`–`d3`: quality of the role-play.

| Item | Japanese | English |
|---|---|---|
| `a1` | クライエントは、聴いてもらえた・わかってもらえたと感じていた | The client felt listened to and understood (cf. `q1`) |
| `a2` | クライエントに新しい気づきや体験があった | The client gained new insights or experiences (cf. `q3`) |
| `a3` | クライエントは、一緒に考えながら取り組めたと感じていた | The client felt we worked on it by thinking together (cf. `q6`) |
| `a4` | クライエントにとって、今回の相談は価値があった | This session was worthwhile for the client (cf. `q10`) |
| `a5` | クライエントは、今後もこのカウンセラーに相談したいと思っている | The client would like to consult this counselor again (cf. `q11`) |
| `c1` | 今回新たにわかった重要なこと | Important things learned in this session |
| `c2` | クライエントの主訴・目標についての現時点での理解 | Current understanding of the client's main concern and goals |
| `c3` | 前回の未解決事項のうち、今回扱えた・解決したこと | Issues left from the last session that were addressed or resolved (sessions 2–3) |
| `c4` | 未解決の事項 | Unresolved issues |
| `c5` | 次回確認したいこと・扱いたいこと | What to check or work on next time (sessions 1–2) |
| `d1` | クライエント役の話し方は自然で、実際の相談に近かった | The client's way of speaking was natural and close to real counseling (0–5) |
| `d2` | クライエント役の設定や状態は、前回から一貫していた | The client's background and state were consistent with the last session (0–5, sessions 2–3) |
| `d3` | 不自然だった点（任意） | Anything unnatural (free text, optional) |

### `scenarios.jsonl`

Each client played one scenario across all of their sessions. The scenarios were created with an LLM from [KokoroChat](https://github.com/UEC-InabaLab/KokoroChat) dialogues. `kokorochat_source` names the KokoroChat dialogue a scenario was made from.

| Field | Description |
|---|---|
| `scenario_id`, `title`, `intro` | ID, title and one-line introduction |
| `age`, `age_band`, `occupation` | The role's age, age band and occupation |
| `gender`, `gender_label`, `gender_flexible` | Gender of the original KokoroChat client, gender shown to participants, and whether the role could be played by another gender |
| `topic`, `topic_sub` | Topic category (as in KokoroChat) and subtopic |
| `sheet` | The scenario sheet: `profile`, `reason` (reason for consulting), `history`, `feelings`, `session2` and `session3` (what has happened since the last session and what to bring up), `prep` (points to think through before the first session) |
| `kokorochat_source` | Source KokoroChat dialogue |

### `participants.jsonl`

`participant_id` (`K…` counselor, `C…` client), `role`, and the self-reported `gender` and `age_band`. For counselors, `experience_years` (years of counseling experience) and `qualifications` are also given; both are `null` for clients.

### `recaps.jsonl`

Before the 2nd and 3rd sessions, each client read 「前回のふりかえり」, a summary of the previous session written by an LLM (GPT-6.2 Sol) and addressed to them as the person they play. It covers only what was said, under four headings: what they talked about (situation and events), the feelings they talked about, what they discussed or decided with the counselor, and topics left for next time. The summaries were shown without editing, and the page told the clients that they were AI-generated and should be read as a reference. Below the summary, every client saw the same three questions to think about (not answered in the system): whether the person's situation or feelings had changed in the week since the last session (前回の相談から約1週間、人物の状況や気持ちに変化はありましたか), what the person had felt or thought about since then (前回の相談のあと、人物はどんなことを感じたり考えたりしていましたか), and what the person most wanted to talk about this time (今回、人物がいちばん話したいことは何ですか). Counselors did not see these summaries; before each session they were shown their own notes from the earlier sessions (`c1`–`c5` in `counselor_questionnaire.jsonl`).

| Field | Description |
|---|---|
| `session_id` | The session that was summarized |
| `counselor_id` | Counselor ID |
| `shown_before` | The session before which the summary was shown |
| `model` | Model that wrote the summary |
| `text` | The summary |

## 📏 Evaluation

The benchmark task in the paper is to predict the client's six ratings (`a1`–`a3`, `b1`–`b3`, −3 to +3) at each moment in `moment_ratings.jsonl`.

**Split.** `data/folds.json` gives the 3-fold cross-validation split by counselor used in the paper (5–6 counselors, 15 clients and 45 sessions per fold). All sessions of a counselor are in the same fold, and each client has one counselor, so no client or counselor of a test session appears in the training data. To test fold *k*, train on the other two folds; for early stopping or model selection, hold out the sessions of the `dev_counselor` of fold (*k* + 1) mod 3.

**Metrics.**
- **Within-session Spearman ρ<sub>w</sub>** (main metric): for each session and item, Spearman's ρ between the predicted and the actual ratings at the session's 20 moments, averaged over the six items and then over sessions. It measures whether a model can tell the moments when the client felt better from those when they felt worse. A constant prediction within a session gets ρ = 0; a session–item pair whose actual ratings are constant is skipped.
- **Detrended ρ<sub>w</sub>**: the A ratings tend to rise during a session, so a model can get a positive ρ<sub>w</sub> just by following this trend. Within each session, the linear trend over time (`time_sec`) is removed from both the predicted and the actual ratings before ρ<sub>w</sub> is computed.
- **MAE** on the original scale, which also reflects whether a model gets each client's overall level right.

[`evaluation/evaluate.py`](https://github.com/ZhiyangQi/KokoroChat-M3/blob/main/evaluation/evaluate.py) computes these metrics from a predictions file and makes two cross-validated baselines (Python with numpy and scipy; the baselines also need scikit-learn). Moments without a prediction count as 0. `--compare` runs a paired Wilcoxon signed-rank test over sessions, as in the paper.

```bash
python evaluate.py --data data --pred predictions.jsonl   # one line per moment: session_id, utterance_id, a1 … b3
python evaluate.py --data data --baseline position --out position.jsonl
```

| Baseline (all 135 sessions) | ρ<sub>w</sub> | Detrended ρ<sub>w</sub> | MAE |
|---|---|---|---|
| Mean of the training folds | .000 | .000 | 1.149 |
| Position (relative time in the session, ridge regression) | .204 | .000 | 1.141 |

## 🔒 De-identification

Given the role-play design and the privacy of counseling, participants were asked not to use their real names, and the clients talked about the concern in their scenario, not their own (they were also asked not to mention their own experiences or real people; see `scenario_common_rules.txt`). Even so, the text was de-identified as follows.

- Person names are replaced with `[NAME_1]`, `[NAME_2]`, … This covers participants' real names, the names clients used in the role-play, and people mentioned in the conversation. Within a case, the same person has the same number in every file.
- Place names are kept. Names that do not refer to people (pets, characters, works, etc.) are kept.
- Free-text answers in the questionnaires and ratings, and the session recaps, are de-identified in the same way.
- Participant information is limited to gender and age band (plus experience and qualifications for counselors), and no dates are included.
- The translations are made from the de-identified text and contain the same tags.

## 📥 Data Access

| Part | Where | Access |
|---|---|---|
| Transcripts (verbatim and cleaned) and translations, moment-level ratings, questionnaires, session recaps, scenarios, participant attributes | This repository | Open |
| Video and audio | [ZhiyangQi/KokoroChat-M3-Video](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3-Video) | On application |

Code and updates: [GitHub](https://github.com/ZhiyangQi/KokoroChat-M3)

## 💬 Questions

If you have any questions, please open a discussion in the [Community](https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3/discussions) tab of this repository or an [issue on GitHub](https://github.com/ZhiyangQi/KokoroChat-M3/issues), or feel free to contact the first author, [Zhiyang Qi](https://zhiyangqi.github.io/).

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
