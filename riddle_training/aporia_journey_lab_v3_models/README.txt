APORIA — JOURNEY LABORATORY V3 / COMMUNITY MODELS

INSTALL (Mac, existing AI-Walk-Organised project)
1. Unzip the download.
2. Move the entire aporia_journey_lab_v3_models folder to:
   ~/Documents/AI-Walk-Organised/riddle_training/
3. Stop other running MLX labs / Live V4 (Control+C in their terminals).
4. Open Terminal in VS Code and paste:
   cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_journey_lab_v3_models
   bash Start-Journey-Lab.command
5. Open http://127.0.0.1:8007/ on your Mac.

To install the two community models, before step 4, run:
   cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_journey_lab_v3_models
   bash Install-Models.command

Choose 1 for ArityFlow, 2 for RP Mahou or 3 for both. You can run
the installer again to add the other model. Already installed models
are skipped. It uses Hugging Face's local cache and converts full
weights using the existing MLX environment; no additional training or
dependency upgrades are performed. Source weights are about 8 GB per
4B model, plus around 2.3 GB converted per model. Keep 15 GB free for
each installation; around 26–30 GB free before starting both is prudent.
The installer does not remove source downloads or existing files.
The local 4-bit checkpoints live in riddle_training/community_models/.
The converted model must pass a load/chat-template check before appearing
in the lab. If conversion fails, keep the terminal error and send it
to ChatGPT. Reopen the lab after any successful installation.

Source repositories (Apache 2.0 licences per their model cards):
https://huggingface.co/ArityFlow/ArityFlow-Qwen3-4B-Instruct-2507-RolePlay
https://huggingface.co/Pranavz/qwen-4b-2507-rp-mahou

Both use the exact same instruction text and their own chat templates
as Qwen Instruct. They are separate full models, not adapters applied to
your existing base. Actual source model ID and revision are logged.
No prompt, memory, or generation defaults have been changed from V3.
For a first comparison, choose fixed seed and regenerate the same
opening or encounter with each model. Keep the input and settings fixed.
Then test the selected model through the whole journey.

No existing files or training are overwritten. This lab uses the existing
Python environment and existing LoRA adapters. It loads only the selected
text model at a time; model changes may take a little time. The existing
photographic worker is reused if available.

FIRST TEST
Choose Collection or Mystery, and keep the default adapter (Lab 02 if
available). Begin with the opening. The complete opening is the trigger
plus its continuation for a base-model adapter. For Instruct, the returned
text is a standalone opening. Accept only when it gives you something to
investigate. Then perform four encounters, each with a photographic
description and optionally a short discovery to remember. At the end,
generate and accept a final artefact.

The opening, encounter and ending settings are individually editable.
Default suggestions: seed 63, temperature .9, repetition penalty 1.1,
160/100/160 max tokens, 100 extra closing tokens for base models.
The Instruct model uses its chat template and does not receive a second
closure pass; incomplete endings are trimmed if possible.
The token limit is not a guaranteed minimum.

MEMORY
Full dialogue: all previous riddles and responses.
Latest exchange: just the last riddle and response.
Progressive discoveries: only the accumulated discovery fields (fallback:
photographic description). You determine what survives in this field.
Premise only: no previous exchanges.
Every encounter retains the full opening, and the final receives all four
actual photographic descriptions regardless of memory setting.
The memory panel shows this selection; Preview model input shows the
prompt (for Instruct, preview is chat content and the actual formatted
input is recorded after generating).

RETRIES
Each stage starts at the base seed. In advance mode, every completed
attempt, even an empty output, increments the next seed by one. Fixed
mode keeps the same seed for a controlled comparison. Use this attempt
in the sidebar restores an earlier result with its original prompt,
geography and generation record. To compare memory without changing
other variables, switch retry behaviour to fixed and regenerate at the
same encounter before accepting. A selected result always retains its
actual settings in the archive, even if the current controls changed.

OPTIONAL MODEL
Qwen3 Instruct (optional download) is the existing MLX model
mlx-community/Qwen3-4B-Instruct-2507-4bit (~2.26 GB). Selecting it does
not download anything until generation. It is instruction-tuned, not
a bespoke Aporia storytelling or riddle model. You can try it only for
the opening and ending, preserving your own adapter for encounters.
Do not try to apply existing base-model LoRA adapters to the Instruct model.

ARCHIVE
Runs are stored under aporia_journey_lab_v3_models/runs/<run ID>/.
All generation attempts and their exact inputs/raw outputs are saved;
comparison.json records the journey and current draft. Download JSON
to send a comparison to ChatGPT. Photographs are kept separately in
the local run directory, not embedded in exported JSON.
The laboratory is private/local only; refresh starts a new journey
(the earlier archives remain). No GPS, routing, game timer, public
archive or live game integration. Geography input is explicitly simulated
unless you replace it with verified local details.

VALIDATION
Python/JS syntax and nine backend tests pass using stub generation.
Actual model downloads, conversion, MLX inference, photo translation, and end-to-end browser operation
on your Mac have not been verified here.
