<p align="center"><b>English</b> | <a href="README_ja.md">日本語</a> | <a href="README_zh.md">中文</a></p>

# KokoroChat-M³ Data Collection System

This is the web system used to collect KokoroChat-M³. Professional counselors and participants playing the role of clients hold role-play counseling sessions over video calls. The system records each session, transcribes it, and then lets the client replay the recording and give moment-level feedback.

> The user interface is in Japanese. For full Japanese documentation of every feature, see [MANUAL_ja.md](MANUAL_ja.md). For the Google Cloud setup, see [infra/README.md](infra/README.md) (also in Japanese).

<p align="center">
  <img src="assets/data_collection.png" alt="Data collection workflow" width="900">
</p>
<p align="center"><em>Data collection workflow.</em></p>

## ✨ Features

- **Accounts and roles**: clients (role-players), counselors, staff, and researchers sign in with an ID and password. Each role sees only its own pages.
- **Electronic consent**: participants read the study explanation and consent form, tick every item, and sign by typing their name before they can use the system.
- **Scenario selection**: each client chooses one persona sheet to play. A scenario can be chosen by only one client, and the number of clients per topic is capped.
- **Scheduling**: clients register the weekly times they are available, in 30-minute slots. Counselors pick clients and fix three weekly sessions.
- **Device check**: participants test their camera, microphone, speakers, and network speed before the sessions.
- **Entry checks**: before entering a session room, the page tests the connection for about 15 seconds and refuses entry on a weak line (upload under 1.2 Mbps, packet loss over 3%, or delay over 300 ms), from a phone or tablet, or with a portrait camera. The network test can be switched off with `python -m scripts.admin netgate off`.
- **Video calls and recording** ([LiveKit](https://livekit.io/)): recording starts automatically when both people are in the room and stops when one leaves. Each person is recorded to a separate MP4, plus a mixed room audio track.
- **Automatic processing** (Cloud Run job):
  - aligns the recordings by cross-correlating each person's audio with the room audio
  - composes a side-by-side video
  - detects speech with Silero VAD and transcribes it with the OpenAI speech-to-text API
  - segments the transcript into turns and places 10 fixed rating points
- **Moment-level client feedback**: while replaying the recording, clients rate 10 fixed points and 10 moments they choose themselves. They rate their own state (A1–A3) and their reaction to the counselor's preceding utterance (B1–B3) on a −3 to +3 scale.
- **Post-session questionnaires**: one for clients and one for counselors. Their wording is in `app/items.py`.
- **Recaps**: before sessions 2 and 3, clients see an LLM-written summary of the previous sessions.
- **Data export**: researchers can download all ratings, questionnaires, and transcripts as CSV files in one ZIP.

<p align="center">
  <img src="assets/appendix_system.png" alt="Main screens of the system" width="800">
</p>
<p align="center"><em>Main screens: (a) scenario selection, (b) weekly availability, (c) online session, (d) moment-level feedback, (e, f) post-session questionnaires. The labels are translated into English here; the actual interface is in Japanese.</em></p>

## 🚀 Quick start (local)

Requirements: Python 3.9 or later. ffmpeg is needed only for processing recordings.

```bash
cd collection_system
bash start.sh
```

Then open http://localhost:8000. On the first run, `start.sh` creates a virtual environment and demo data. It prints the demo IDs and passwords and saves them to `data/logins.txt`. The demo recording in `demo/` is synthetic: coloured boxes with subtitles and an invented dialogue. You can rebuild it with `python scripts/build_demo_media.py`.

When run locally, the system stores its data in SQLite and its files on disk. Video calls need LiveKit settings (see below).

To process recordings, download the Silero VAD model (MIT License) first:

```bash
curl -L -o app/data/silero_vad.onnx \
  https://raw.githubusercontent.com/snakers4/silero-vad/v5.1.2/src/silero_vad/data/silero_vad.onnx
```

## ⚙️ Configuration

All settings are read from environment variables. See [.env.example](.env.example) for the full list. The main ones are:

| Variable | Purpose |
|---|---|
| `EVAL_BACKEND` / `EVAL_STORAGE` | `sqlite` / `local` (default), or `firestore` / `gcs` on Google Cloud |
| `EVAL_BUCKET`, `GOOGLE_CLOUD_PROJECT` | Cloud Storage bucket and project (Google Cloud only) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | LiveKit project for video calls |
| `LIVEKIT_EGRESS_GCP_KEY` | Service account key that LiveKit uses to upload recordings (write-only) |
| `OPENAI_API_KEY` or `EVAL_OPENAI_SECRET` | Speech-to-text and recaps |
| `EVAL_DATA_KEY` or `EVAL_DATA_KEY_SECRET` | Key used to encrypt the stored password copies |
| `EVAL_ETHICS_NO` | Ethics approval number shown on the consent pages (optional) |

Study parameters, such as the number of rating points, deadlines, session gaps, and the end of the collection period, are set in `app/config.py`.

## ☁️ Deploying on Google Cloud

`infra/terraform` sets up Cloud Run, Firestore, Cloud Storage, Artifact Registry, and Secret Manager. `infra/deploy.sh` builds and deploys the app with Cloud Build. Credentials are kept only in Secret Manager: `livekit-api-key`, `livekit-api-secret`, `livekit-egress-key`, `openai-api-key`, and `app-data-key`. They never go into the code, the Terraform state, or this repository. For details, see [infra/README.md](infra/README.md).

## 🔧 Adapting the system to your study

- **Scenarios**: `app/data/scenarios.json` contains two fictional examples that show the format. The full scenario set is released with the dataset.
- **Consent texts**: `app/data/consent.json` is a template. Build your own from the approved Word documents with `python -m scripts.consent_from_docx explanation.docx consent.docx --version "..."`.
- **Rating items and questionnaires**: `app/items.py`.
- **Guide pages**: the screenshots used in the participant guides (`app/static/guide/*.jpg`) are not included.

## 📜 License

The code is released under the [MIT License](LICENSE). The bundled LiveKit client SDK (`app/static/vendor/`) is licensed under Apache-2.0. The Silero VAD model, which you download separately, is licensed under MIT.

If you use this system, please cite the KokoroChat-M³ paper (see the [main README](../README.md#citation)).
