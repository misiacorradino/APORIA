APORIA — INTEGRATED WALK V2 / MYSTERY TEST

INSTALL
Extract aporia_integrated_walk_v2 into:
~/Documents/AI-Walk-Organised/riddle_training/

Stop the previous lab with Control+C in its terminal.
Then run:
cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_integrated_walk_v2
bash Start-Journey-Lab.command

Safari opens http://127.0.0.1:8013/ (or open it yourself).
Reuses the existing .venv, adapters, installed community_models and
photographic worker. No new model download is needed if ArityFlow and
Mahou are installed. Earlier labs and archives are untouched.

FIRST TEST
1. Keep Mystery selected. Choose a companion (or travel alone).
2. Generate an opening, review and accept it.
3. Enter a real observed territory description or keep the illustrative
   sample for a desk test. Generate a riddle with your trained adapter.
4. Ask for a hint only if useful. No manual copying or selection.
   Photograph an object or type a description, and optionally explain
   how you interpret it as evidence. Accept & continue.
5. Repeat for the next encounters: evidence, possible witness/trace,
   connection/contradiction, possible resolution.
6. Generate and accept a fictional conclusion based on all four
   discoveries. Save or download the journey JSON.

Defaults are provisional: seed 63, Twins, ArityFlow (if installed)
for opening/ending/mediation/companion, Lab 02 for riddles when found.
Both installed roleplay models can be selected for companion and
mediation. Companion character methods are taken from the previous lab.
Settings can be inspected under Advanced generation settings; use the
same settings for comparisons. Creature/collection are retained for
later testing but Mystery is the priority.
No starting photograph is necessary. Photo translation is optional.

AUTOMATIC HINT
The server uses the exact archived riddle for that encounter, plus its
fictional premise, territory, and previous accepted discoveries.
The companion selects one existing vocabulary characteristic, generates
one new phrase, chooses a character-specific operation, and provides
numbered riddle fragments. Python resolves the actual text from those indices; the model cannot quote the premise as riddle evidence. A small synonym/phrase normalization check rejects obvious duplicates including elevated / appears elevated. Neither the synonym list nor the fragment check guarantees semantic relevance. Invalid structural output gets one retry. The original, unchanged character rule
is filled with the two selected expressions. The optional voiced
version gets one retry if incomplete or if it omits either phrase.
If failed, the constructed rule remains. If extraction fails twice,
no hint is invented; ask again or continue. Both raw outputs and the
selection are archived, associated with the exact generation ID.
These checks are structural, not proof of semantic relevance, safety,
grammatical completeness, or correct interpretation. Review every
output. Explore only publicly accessible, safe places.

CONTINUITY
The accepted opening is retained. Mystery encounters 1–4 can use the revised mediation pipeline (other modes still start mediation at encounter 2): accepted discoveries + premise + local
geography are condensed into a structured narrative state (event, question, focus and fragments). The short fragments plus focus are passed to the trained riddle adapter, and the focus is visible and supplied to the companion. Previous accepted states are retained. The opening prompt requests two or three concise sentences without invented real named locations; the default opening token cap was reduced to 120. Other generation settings remain unchanged. The mediator is not the riddle generator. The ending
receives all four image descriptions and interpretations; the mystery
conclusion is explicitly fictional, not a claim about a real event.
Accepted discoveries are kept separately from rejected attempts.

ARCHIVE
A private local folder runs/<run ID>/ contains exact prompts, raw model
outputs, mediation attempts, hint attempts, photos (if translated)
and comparison.json. Download JSON for portability and evaluation.
The archive is not yet a graphical map or publicly shared. At this
stage there is no reload/resume interface; restarting starts a new
journey while retaining the previous archive.

SCOPE
This is a simulated integrated lab, not yet a GPS app. Territory text
is manually entered or illustrative, not geofenced. Timers, automatic
map-derived territories, notifications, and the public archive are
next-stage work. No new lore or previous-project characters added.
Tests use mocked inference and were run outside Apple MLX; the real
model generations and mobile behavior require testing on the Mac.
For tests: ../../.venv/bin/python -m unittest -q test_lab.py test_companion.py
