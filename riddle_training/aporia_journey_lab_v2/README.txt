APORIA — JOURNEY LABORATORY V2 / PREMISE + FOUR ENCOUNTERS

Installation (Mac, existing AI-Walk-Organised project):
1. Unzip the downloaded file.
2. Move the whole aporia_journey_lab_v2 folder into
   ~/Documents/AI-Walk-Organised/riddle_training/
   (alongside photographic_lab and adapters).
3. Stop Live V4 and any other MLX laboratories before testing (Control+C in
   each running server terminal). This avoids loading multiple models in memory.
4. In a new VS Code terminal paste:
   cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_journey_lab_v2
   bash Start-Journey-Lab.command
5. Open http://127.0.0.1:8005/ on your Mac.

No existing files are overwritten. This lab is local-only, not yet linked to
the main navigation or Tailscale. It uses your existing main Python environment,
hurricane_02_engine.get_live_model(), adapters and the V4 vision worker.

First experiment:
- Use the preferred existing Lab 02 adapter if present; 42, .9, 120 tokens,
  100 extra closing tokens, repetition penalty 1, all exchanges memory.
- Replace the clearly labelled illustrative geography with your own observed
  or verified territory data. No automatic map retrieval in this lab.
- Optionally choose one photograph, translate it, and review its description.
  You can also enter a description manually. Leave it empty for geography only.
- Encounter 0: preview or edit each opening trigger, then generate the three
  premises. A premise is an opening situation, not the first riddle.
- If the output is uninteresting, edit its trigger and click Regenerate.
  Each regeneration increases that mode's seed by one (shown and archived).
  The shared base seed stays fixed, and later encounters use that base seed.
- Accept one premise per mode and click Begin the four encounters. No photo
  response is required for Encounter 0. First encounter initially reuses the
  premise territory, which you can edit before generation.
- The accepted premise stays in the exact model input throughout the journey,
  independently of the encounter memory setting. The final artefact receives
  the premise and all four exchanges.
- Preview each exact prompt. Edit the linguistic trigger for each mode.
- Generate all three. For every encounter, use the same response caption for
  a controlled comparison, or enter a separate imagined photographic response
  to each mode to test the human's agency. A common response image can be
  translated by the existing vision worker. Separate responses are typed.
- Add observations to each mode. Click Next encounter, enter the next shared
  geography, and repeat. Four encounters, then generate final artefacts.
- Finish and save, and download the comparison JSON.

Generation settings and initial photograph remain fixed after the first
generation; geography is fixed within a round. A failed output can be retried
by changing its trigger. Every model attempt, actual prompt and raw output is
saved; punctuation is completed with extra tokens or trimmed, never invented.
No automatic answer validation, image generation, GPS, live territories,
timer, public archive or companion mechanic is included yet. The initial
stage labels and triggers are proposed test material, not permanent game rules.

Runs are stored locally under aporia_journey_lab_v2/runs/<run ID>/.
Photo files and translations are kept there. The JSON is not a ZIP of images.
Nothing is published. Download JSON before closing if you want to send results
to ChatGPT; refreshing starts a new comparison (existing archives remain).

Validation: Python and JavaScript syntax checked; premise requirement, prompt
progression, permanent premise memory, archive save and stubbed model
generation tested. Full browser interaction could not be tested here. Actual Apple MLX generation
and V4 photo worker require your Mac and are not tested in this environment.
