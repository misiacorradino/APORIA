APORIA / COMPANION LABORATORY

This is a separate local research tool. It uses the two previously
installed community models without retraining or modifying them.

1. Unzip the folder and move it inside
   ~/Documents/AI-Walk-Organised/riddle_training/
2. Stop your current laboratory (Control+C).
3. From VS Code Terminal:
   cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_companion_lab
   bash Start-Companion-Lab.command
4. Open http://127.0.0.1:8009/ if the browser doesn't open.

Uses ../../.venv/bin/python and shared ../community_models/.
Both models must already be installed using the earlier installer.
No downloads or new libraries are required for an existing installation.

FIRST TEST
The opening example is adapted from your previous creature journey.
Choose The Twins, compare both models, and press Ask companion.
Then switch to The Storyteller and The Bird while keeping the riddle,
geography, premise, memory and model settings unchanged.
Repeat with a different riddle from your trained model.
Defaults: seed 63, temperature .7, max tokens 90, repetition penalty 1.1.
All text and character directions are editable. These character prompts
are experimental suggestions, not your final character lore.
The hint is prompted to be concise, observable, open-ended, playful and
safe; no claim that the model will always obey. Review outputs.
The model is never asked to replace or regenerate the original riddle.

Review/score each hint separately and record your observations.
Use Save to Mac after changing notes, or Download JSON to include them in
a portable export. The lab records exact model inputs, raw output, source
revision and runtime. It archives each generation even before ratings.
Runs are stored under runs/<run ID>/; refreshing starts a new test.
Model changes may take time because only one model is retained at once.
This is not integrated into a live walk yet.

Validation: Python and JS syntax checked, backend API tests pass with
stubbed inference. Real inference and browser behavior on your Mac need
testing. Earlier labs, archives and models are not changed.
