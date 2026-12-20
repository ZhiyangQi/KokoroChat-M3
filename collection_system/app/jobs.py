"""Start background processing: a Cloud Run job execution on Google Cloud, a local thread otherwise."""
import os
import threading

PROCESS_JOB = os.environ.get("EVAL_PROCESS_JOB", "")      # e.g. eval-process
REGION = os.environ.get("EVAL_REGION", "asia-northeast1")


def start_live_processing(sid, wait=True):
    return start_job(["process-live", sid] + ([] if wait else ["--no-wait"]))


def start_job(args):
    """Run `python -m app.worker <args>` as a job execution (or a local thread)."""
    if not PROCESS_JOB:
        from .config import STORAGE
        if STORAGE == "gcs":  # on Cloud Run the web container is too small for this; the job must be set up
            raise RuntimeError("EVAL_PROCESS_JOB is not set")
        from .worker import main
        threading.Thread(target=main, args=(args,), daemon=True).start()
        return "thread"
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    creds, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or project
    url = f"https://run.googleapis.com/v2/projects/{project}/locations/{REGION}/jobs/{PROCESS_JOB}:run"
    r = AuthorizedSession(creds).post(url, json={"overrides": {"containerOverrides": [{"args": args}]}}, timeout=30)
    r.raise_for_status()
    return r.json().get("name", "")
