APORIA / COMPANION RULES LAB
Separate local lab; preserves previous free-generation experiments.

Install the extracted folder aporia_companion_rules inside
~/Documents/AI-Walk-Organised/riddle_training/
Stop the previous lab with Control+C, then run:
cd ~/Documents/AI-Walk-Organised/riddle_training/aporia_companion_rules
bash Start-Companion-Lab.command
Open http://127.0.0.1:8010/

No new downloads needed. Uses existing .venv and ../community_models/.
Manual rules can run without either model.

FIRST TEST
1. Keep the existing example riddle, Appearance and The Twins.
2. With the default buried / elevated / Duality selection, construct
   a rule-based hint. This is a MANUAL selection, no LLM call.
3. Choose RP Mahou or ArityFlow, seed 63, temperature .4 and 120 tokens.
   Extract characteristics: model selects two vocabulary indices and
   one rule index, and quotes a short exact phrase of the original riddle.
   The JSON is checked, not assumed valid. Invalid responses remain in
   the archive and can be retried or replaced by manual choices.
4. Review the selected fields, optionally edit, and construct the rule.
5. Optionally press Express as companion. The model receives the actual
   constructed hint, not the original riddle or the entire geography.
   Temperature .6, 60 tokens. Compare the rule against the expression.
   The model is instructed not to change the operation, characteristics
   or goal; this is not guaranteed by the software.
6. Compare another model using the same input and seed.
   Change companion and see how a different operation changes the hint.
   Compare against the old Companion Laboratory's free-generation test.

Rules and vocabulary are editable. These are provisional suggestions.
Templates must use {a}, {b}, {goal} placeholders. Characteristics
are adjective phrases, not claims about existing real-world objects.
Rules do not verify that a matching object actually exists. Review
and adapt the candidates to the real environment. The lab uses
simulated geography and does not provide navigation.

Archives record all inputs, selections, exact model prompts, raw model
output and timings. Save notes before leaving, or download JSON.
Refreshing starts a new run. All previous labs and training remain intact.
Python/JS syntax and six API/logic tests checked with stubbed inference.
Actual MLX generation and browser operation on your Mac need testing.
