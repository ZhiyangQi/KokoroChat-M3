#!/bin/bash
# 起動：ターミナルで  bash start.sh   （初回は数分かかります）
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9 以上が必要です"; exit 1; }
if [ ! -d .venv ]; then
  echo "初回セットアップ中..."
  $PY -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi
if [ ! -f data/eval.db ]; then
  .venv/bin/python -m scripts.make_demo
else
  [ -f data/logins.txt ] && cat data/logins.txt
fi
echo ""
echo "→ http://localhost:${PORT:-8000} で起動します（止めるときは Ctrl+C）"
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
