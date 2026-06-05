#!/bin/sh
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
. .venv/bin/activate
pip install -r requirements.txt
PLATFORM_HOST=0.0.0.0 python app.py
