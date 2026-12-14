#!/usr/bin/env bash
# TRANSEXPERT Cloud — تشغيل الخادم الحقيقي | run the real server
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install --upgrade pip >/dev/null
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi
echo "TRANSEXPERT Cloud → http://127.0.0.1:8000"
python server.py
