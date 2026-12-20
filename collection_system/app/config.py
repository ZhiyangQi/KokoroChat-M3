"""Settings. Override with environment variables (see README)."""
import os
from datetime import timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("EVAL_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "eval.db"
MEDIA_DIR = DATA_DIR / "media"

# Where data lives.
#   local (default): SQLite file + files under data/media   (for running on a laptop)
#   Google Cloud   : EVAL_BACKEND=firestore, EVAL_STORAGE=gcs, EVAL_BUCKET=<bucket>
BACKEND = os.environ.get("EVAL_BACKEND", "sqlite")
STORAGE = os.environ.get("EVAL_STORAGE", "local")
BUCKET = os.environ.get("EVAL_BUCKET", "")
GCP_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
FIRESTORE_DB = os.environ.get("EVAL_FIRESTORE_DB", "(default)")

# Speech recognition backend: auto | none | faster-whisper | mlx-whisper
ASR_BACKEND = os.environ.get("EVAL_ASR", "auto")
ASR_MODEL = os.environ.get("EVAL_ASR_MODEL", "")  # empty = backend default
RECAP_MODEL = os.environ.get("EVAL_RECAP_MODEL", "gpt-6.2-sol")  # 「前回のふりかえり」 summaries (recap.py)

JST = timezone(timedelta(hours=9))

# ① time-point evaluation
N_FIXED = 10            # fixed points per session
N_SELF = 10             # self-selected points per session
MIN_PER_HALF = 3        # self-selected points required in each half
MIN_GAP_SEC = 30        # minimum distance between self-selected points
TP_MIN_MIN = 20         # ① can be submitted only after this many minutes on the page (visible; kept across reloads)
TP_SAME_WARN = 5        # ① asks before submitting when this many points have all six ratings equal
# ④ counsellor's prediction (2026-12-09, researcher's request, human reference for the models): on the ① page of their
# own session 1, counsellors rate the client's state (A items only) at the 10 fixed points. Switch: settings kpred_enabled.
KPRED_SESSIONS = (1,)
KPRED_MIN_MIN = 10      # ④ can be submitted only after this many minutes on the page
FIXED_MIN_GAP_SEC = 60  # minimum distance between fixed points
DEADLINE_HOURS = 24     # ① due this many hours after the recording is ready

# Online calls (LiveKit). Empty = the call feature is hidden.
LIVEKIT_URL = os.environ.get("LIVEKIT_URL", "")            # wss://<project>.livekit.cloud
LIVEKIT_API_KEY = os.environ.get("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET = os.environ.get("LIVEKIT_API_SECRET", "")
LIVEKIT_EGRESS_GCP_KEY = os.environ.get("LIVEKIT_EGRESS_GCP_KEY", "")  # service account JSON (write-only to the bucket)
CALL_OPEN_BEFORE_MIN = 60   # (no longer used for the room: it opens as soon as the dates are set)
# Test accounts that still go through the consent form, so the researcher can check it (TK05 is the researcher's own)
CONSENT_TEST_IDS = {x.strip() for x in os.environ.get("EVAL_CONSENT_TEST_IDS", "").split(",") if x.strip()}
ETHICS_NO = os.environ.get("EVAL_ETHICS_NO", "")  # ethics approval number shown on the consent pages (optional)
AUTO_DONE_MIN = 30          # a session with at least this many minutes of recording is marked 実施済み after processing
                            # (and ① opens); shorter → proc_status 'short' (30 since 2026-11-25, was 20)
SESSION_GAP_DAYS = (6, 8)   # sessions 2 and 3: this many days after the previous session (counselors change dates)
CALL_REMIND_MIN = 45        # the room shows a reminder this many minutes after the two met (elapsed time is always shown)
CALL_TARGET_MIN = 50        # sessions should end by this many minutes (the clock turns red)
CALL_CLOCK_GAP_MIN = 30     # the room clock keeps running through drop-outs shorter than this; a longer pause restarts it
RETRY_GAP_MIN = 30          # recordings more than this many minutes apart are separate tries (a redo): only the last is used

# Scenario selection by clients (the researcher can change the caps per topic on the scenario page)
SCENARIO_TOPIC_CAP = 6      # default: how many clients may choose scenarios of the same topic

# Weekly availability (clients) and matching (counselors pick clients and set a weekly start time)
AVAIL_FROM_HOUR = 7         # first 30-min slot starts at 07:00
AVAIL_TO_HOUR = 23          # last slot ends at 23:00
SESSION_BLOCK_MIN = 60      # a start time needs this many minutes free in the client's availability
COUNSELOR_MAX_CLIENTS = 6   # clients one counselor may take (3 → 6 on 2026-11-27, agreed with iDEAR)
# Last day of the collection period: counselors can only choose a first date whose third session (two weeks later)
# falls on or before this day. Staff can still move single sessions. Sun Dec 20 → Tue Dec 22 on 2026-12-03
# (researcher's decision, so the last pairs can still be scheduled, e.g. Tuesdays Dec 8 / 15 / 22).
SCHEDULE_END_DATE = os.environ.get("EVAL_SCHEDULE_END", "2026-12-22")
MESSAGE_MAX_CHARS = 2000

# Shown in the user guides and on the login page (who participants contact when something goes wrong)
SUPPORT_CONTACT = os.environ.get("EVAL_SUPPORT_CONTACT", "運営事務局（参加のご案内に記載の連絡先）")

COOKIE_NAME = "eval_token"
COOKIE_SECURE = os.environ.get("EVAL_COOKIE_SECURE", "0") == "1"  # set 1 behind HTTPS
