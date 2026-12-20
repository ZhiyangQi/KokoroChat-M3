"""Recording files.

  LocalStorage – files under data/media; the browser uploads to and plays from this app.
  GCSStorage   – Cloud Storage bucket; the browser uploads straight to the bucket with a short-lived signed URL
                 (Cloud Run limits request bodies to 32 MiB, recordings are hundreds of MB) and plays the video
                 from a signed URL. The bucket's lifecycle rule deletes recordings after a set number of days.
"""
import os
from datetime import timedelta
from pathlib import Path

from .config import BUCKET, MEDIA_DIR, STORAGE

CONTENT_TYPES = {".mp4": "video/mp4", ".m4a": "audio/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg",
                 ".json": "application/json", ".csv": "text/csv", ".vtt": "text/vtt", ".srt": "text/plain"}


def object_name(sid, kind, filename):
    ext = (Path(filename).suffix.lower() or ".bin")[:8]
    return f"sessions/{sid}/{kind}{ext}"


def content_type(name):
    return CONTENT_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


class LocalStorage:
    kind = "local"

    def path(self, name):
        p = (MEDIA_DIR / name).resolve()
        if MEDIA_DIR.resolve() not in p.parents:
            raise ValueError("bad path")
        return p

    def upload_target(self, sid, kind, filename):
        name = object_name(sid, kind, filename)
        return {"name": name, "url": f"/s/session/{sid}/upload_local/{kind}?name={name}", "method": "PUT",
                "headers": {"Content-Type": content_type(name)}}

    def write_stream(self, name, chunks):
        p = self.path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        with open(tmp, "wb") as f:
            for c in chunks:
                f.write(c)
        os.replace(tmp, p)

    def write_bytes(self, name, data):
        self.write_stream(name, [data])

    def exists(self, name):
        return self.path(name).exists()

    def read_bytes(self, name):
        return self.path(name).read_bytes()

    def local_file(self, name):
        return self.path(name)

    def download(self, name, dest):
        import shutil
        shutil.copyfile(self.path(name), dest)

    def upload_file(self, src, name):
        import shutil
        p = self.path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, p)

    def playback_url(self, sid, name):
        return f"/media/{sid}/video"

    def delete_prefix(self, prefix):
        """Delete every file under prefix (e.g. sessions/TC01-S1/); returns how many."""
        import shutil
        root = MEDIA_DIR.resolve() / prefix
        if not root.exists():
            return 0
        n = sum(1 for f in root.rglob("*") if f.is_file())
        shutil.rmtree(root)
        return n

    def list(self, prefix):
        base = MEDIA_DIR.resolve()
        root = self.path(prefix) if (base / prefix).exists() else None
        if not root:
            return []
        from datetime import datetime
        out = []
        for f in sorted(root.rglob("*")):
            if f.is_file():
                st = f.stat()
                out.append({"name": str(f.relative_to(base)), "size": st.st_size,
                            "updated": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")})
        return out

    def file_url(self, sid, name):
        return f"/media/{sid}/file?name={name}"


class GCSStorage:
    kind = "gcs"

    def __init__(self):
        from google.cloud import storage
        token = os.environ.get("EVAL_ACCESS_TOKEN")
        if token:
            from google.oauth2.credentials import Credentials
            self.client = storage.Client(credentials=Credentials(token))
        else:
            self.client = storage.Client()
        self.bucket = self.client.bucket(BUCKET)
        self._creds = None

    def _sign(self, blob, method, minutes, content_type=None):
        """V4 signed URL. On Cloud Run there is no private key, so the IAM signBlob API signs for the
        service account (it holds roles/iam.serviceAccountTokenCreator on itself)."""
        import google.auth
        from google.auth.transport import requests as greq
        if self._creds is None:
            self._creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds = self._creds
        if not creds.valid:
            creds.refresh(greq.Request())
        kw = {}
        if not hasattr(creds, "sign_bytes"):  # metadata-server credentials have no key: sign through IAM
            kw = {"service_account_email": creds.service_account_email, "access_token": creds.token}
        return blob.generate_signed_url(version="v4", expiration=timedelta(minutes=minutes), method=method,
                                        content_type=content_type, **kw)

    def upload_target(self, sid, kind, filename):
        name = object_name(sid, kind, filename)
        ct = content_type(name)
        url = self._sign(self.bucket.blob(name), "PUT", 120, content_type=ct)
        return {"name": name, "url": url, "method": "PUT", "headers": {"Content-Type": ct}}

    def write_bytes(self, name, data):
        self.bucket.blob(name).upload_from_string(data, content_type=content_type(name))

    def exists(self, name):
        return self.bucket.blob(name).exists()

    def read_bytes(self, name):
        return self.bucket.blob(name).download_as_bytes()

    def local_file(self, name):
        return None

    def download(self, name, dest):
        self.bucket.blob(name).download_to_filename(str(dest), timeout=600)

    def upload_file(self, src, name):
        b = self.bucket.blob(name)
        b.chunk_size = 16 * 1024 * 1024
        b.upload_from_filename(str(src), content_type=content_type(name), timeout=600)

    def playback_url(self, sid, name):
        return self._sign(self.bucket.blob(name), "GET", 240)

    def delete_prefix(self, prefix):
        """Delete every object under prefix (e.g. sessions/TC01-S1/); returns how many."""
        n = 0
        for b in self.client.list_blobs(self.bucket, prefix=prefix):
            b.delete()
            n += 1
        return n

    def list(self, prefix):
        from .config import JST   # the bucket reports UTC; staff pages show Japan time (2026-11-28)
        return [{"name": b.name, "size": b.size,
                 "updated": b.updated.astimezone(JST).isoformat(timespec="seconds") if b.updated else ""}
                for b in self.client.list_blobs(self.bucket, prefix=prefix)]

    def file_url(self, sid, name):
        return self._sign(self.bucket.blob(name), "GET", 240)


_store = None


def get():
    global _store
    if _store is None:
        _store = GCSStorage() if STORAGE == "gcs" else LocalStorage()
    return _store
