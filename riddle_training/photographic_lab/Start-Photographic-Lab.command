#!/bin/bash
cd "$HOME/Documents/AI-Walk/riddle_training/photographic_lab" || exit 1
source .venv/bin/activate || exit 1
(sleep 2; open http://127.0.0.1:8004/) &
python lab.py
