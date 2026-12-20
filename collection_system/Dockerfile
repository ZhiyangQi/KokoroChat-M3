# Ubuntu 24.04 on purpose: its ffmpeg (6.1.1) is the build that composed the affected session normally (9 min on 2 CPUs).
# The plain python:3.12-slim tag moved to Debian 13, whose ffmpeg 7.1 finished composing that session and then hung on one
# CPU until the time limit (twice, 2026-11-28); Debian has no 6.1. Python is Ubuntu's 3.12, in a venv.
FROM ubuntu:24.04
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DEBIAN_FRONTEND=noninteractive PATH=/opt/venv/bin:$PATH
# ffmpeg: composing the ① video from the call recordings (Cloud Run job eval-process)
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg python3 python3-venv ca-certificates \
    && rm -rf /var/lib/apt/lists/* && python3 -m venv /opt/venv
WORKDIR /srv
COPY requirements.txt requirements-cloud.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-cloud.txt
COPY app ./app
RUN useradd --system --no-create-home app
USER app
# Cloud Run sets PORT; proxy headers make request URLs https://
# The processing job runs the same image with: python -m app.worker process-live <session>
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips="*"
