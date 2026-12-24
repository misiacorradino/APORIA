#!/bin/bash
cd "$(dirname "$0")" || exit 1
PYTHON="../../.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Place the folder inside AI-Walk-Organised/riddle_training."
  exit 1
fi
(sleep 2; open http://127.0.0.1:8009/) &
exec "$PYTHON" lab.py
