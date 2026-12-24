APORIA / COMPANION HYBRID LABORATORY

Extract aporia_companion_hybrid inside:
~/Documents/AI-Walk-Organised/riddle_training/
Stop the previous lab with Control+C, then run:
cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_companion_hybrid
bash Start-Companion-Lab.command

Open http://127.0.0.1:8011/ if needed.
No new model installations. Existing .venv and community_models reused.
Earlier laboratories and archives stay untouched.

TEST
1. Keep the existing riddle and stage, or paste a new one.
2. Select your companion and ArityFlow or RP Mahou.
3. Click Generate hybrid hint. One model call selects one fixed
   vocabulary entry, proposes one new observable adjective phrase,
   selects one of the unchanged companion operations, specifies order,
   and quotes exact riddle evidence for both characteristics.
4. The backend checks the JSON, fixed index, new phrase format,
   vocabulary duplicates, rule index and exact evidence quotes.
   A valid selection automatically constructs the hint; no second model
   call needed. Invalid selections show the raw result and error.
5. You can manually edit either characteristic, operation and order;
   Construct rule-based hint applies your current selection. Manual
   edits are recorded as such; they do not prove textual grounding.
6. Optional Express as companion compares a generated character voice.
   This may introduce unwanted content; the rule remains available.
7. Save or download the JSON archive. Repeat across models and riddles.

Optional premise and earlier discoveries fields let you supply context
from the Journey Mediation lab manually. This lab does not connect to
GPS or automatically advance journey memory. The existing journey
memory implementation remains untouched.

Validation is structural: exact quotes establish traceability but do not
prove semantic relevance or physical accessibility. The new phrase can
be a synonym of a fixed term despite lexical duplicate checks. Review
all generated hints before real-world use. No automatic voice rewrite
is required. Rules and the existing 32 fixed descriptors are unchanged.

Run ../../.venv/bin/python -m unittest -q test_lab.py.
Tests use mocked inference; actual MLX model behavior on Mac is untested.
