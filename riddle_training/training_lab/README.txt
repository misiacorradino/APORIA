HURRICANE / TRAINING LABORATORY
Place this entire training_lab folder inside ~/Documents/AI-Walk/riddle_training/.
Requires your existing AI-Walk .venv and translation_v3_provenance.jsonl (at riddle_training root or inside translation_v3/). No additional packages beyond existing MLX installation.
Run from Terminal:
cd ~/Documents/AI-Walk/riddle_training
source ../.venv/bin/activate
python training_lab/lab.py
Open http://127.0.0.1:8003/
Or chmod +x training_lab/Start-Laboratory.command and double-click it.
Do not run other MLX training/generation concurrently. Keep server running until jobs finish. The server binds to loopback only.
Corpus and relationships edits are stored in lab_runs/draft.json. Literary mode ignores answers/associations; identity mode uses original answers; personal mode uses only nonempty personal associations. Tags/notes are documentation. Original splits remain fixed; include examples in all three splits for personal training. Preview shows counts and a sample. Each training run starts from base, writes a new dataset snapshot and command to lab_runs/<id>/, and saves a unique adapter under adapters/. Evaluation loads selected adapters and generates raw continuations; save ratings manually. Evaluation weights affect only the weighted rating. Existing datasets and adapters are not overwritten. Original held-out texts are visible to the curator; do not use them to tune evaluation decisions if you want a blind test.
The archive shows lab-created runs only, but the evaluation selector detects existing adapters. A prior interrupted run is marked for log verification on restart. Do not restart the lab while a job is active. The existing AI-Walk server is separate and unchanged. Actual MLX execution must be verified on Apple Silicon; data preparation, HTTP endpoints and code syntax were tested in a separate environment.
