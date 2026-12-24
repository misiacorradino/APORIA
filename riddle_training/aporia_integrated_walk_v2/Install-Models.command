#!/bin/bash
cd "$(dirname "$0")" || exit 1
PYTHON="../../.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Move this folder inside AI-Walk-Organised/riddle_training first."
  exit 1
fi
"$PYTHON" install_models.py status
echo
echo "1 — ArityFlow"
echo "2 — RP Mahou"
echo "3 — Both (requires roughly 25 GB free, including download cache)"
echo "0 — Exit"
read -r -p "Choose which model to install: " choice
case "$choice" in
  1) model=arityflow ;;
  2) model=mahou ;;
  3) model=both ;;
  0) exit 0 ;;
  *) echo "No model selected."; exit 1 ;;
esac
"$PYTHON" install_models.py "$model"
