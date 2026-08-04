#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python seed_demo.py
python run.py
