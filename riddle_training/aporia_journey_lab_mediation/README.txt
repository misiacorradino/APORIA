APORIA — JOURNEY LABORATORY / NARRATIVE MEDIATION

Place the extracted aporia_journey_lab_mediation folder inside:
~/Documents/AI-Walk-Organised/riddle_training/

Stop the previous laboratory (Control+C), then:
cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_journey_lab_mediation
bash Start-Journey-Lab.command

Open http://127.0.0.1:8008/ if Safari doesn't open automatically.

Reuses the existing .venv, adapters, installed community_models and photo
worker. No new download is needed if ArityFlow is already installed.
Nothing is overwritten. This lab has its own runs directory.
If ArityFlow is missing, use the included Install-Models.command, or
select an already installed chat model. Qwen Instruct may download on
first use. Install-Models.command uses the same shared community model
directory as the earlier lab.

FIRST COMPARISON
Creature mode; seed 63; fixed retries; no starting photo.
If ArityFlow is installed, opening and ending default to ArityFlow,
the encounters default to Lab 02 if available, and mediation is on.
Verify the model selections yourself. Use temperature .9, 100 riddle
tokens, repetition penalty 1.1, progressive discoveries for direct
generation. Ending limit: 350. Opening limit: 160.

Accept a premise and first riddle as usual. Provide a photo/description.
At encounter 2, turn mediation OFF and generate. Then turn it ON and
regenerate with the same geography, trigger, accepted evidence, seed,
and riddle settings. Both attempts are logged separately.
Use the archive sidebar to select a preferred result and continue.
Repeat at encounters 3 and 4.

HOW MEDIATION WORKS
Only encounters 2–4 (after an accepted photographic response) can be
mediated. ArityFlow or another chat model receives the full accepted
opening, earlier riddles, photo captions, selected discoveries,
current geography and the next stage. It produces brief narrative
fragments (requested: 2–4, under 45 words). Its settings are fixed at
temperature .6, 120 max tokens and the current attempt seed.
It is instructed not to generate riddles, directions or answers.
The adapter receives only actual geography, the generated fragments,
and the editable linguistic trigger, as a raw completion prompt.
The full premise and previous exchanges are omitted from this second
prompt, not erased from memory. The riddle generator keeps its own
settings and seed. The memory selector is ignored only in mediated
encounters. Other stages and direct generation retain V3 behavior.
The ending always receives the actual four image descriptions.

Exact inputs and raw outputs of both models, fragments, timings,
seeds and model identity are recorded. Review the mediation panel
and the actual riddle input. Empty or token-limit-truncated mediator
outputs do not silently fall back to another method; their standalone
mediation JSON is saved locally, and an error is displayed.
The mediator prompt directs the model to preserve observed details,
but generated text is not verified for factual accuracy or safety.
The user reviews outputs in this research laboratory.

PERFORMANCE
The models load sequentially, not simultaneously. Switching models
may increase wait times. This is a local simulated research lab,
not GPS, live V5, or a public app. Photo translation is optional.
Earlier laboratories and archives remain unchanged.

TESTING
Run ../../.venv/bin/python -m unittest -q test_lab.py from the folder.
Python and JS syntax checked; backend tests use stub generation.
Actual MLX behavior and browser execution on your Mac require testing.
