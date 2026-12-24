HURRICANE TRAINING LABORATORY — LIBRARY EXPANSION

INSTALL
1. Finish any MLX run. Stop the Training Laboratory server with Ctrl+C.
2. Put this entire library_update folder inside ~/Documents/AI-Walk/riddle_training.
3. In Terminal:
   cd ~/Documents/AI-Walk/riddle_training
   source ../.venv/bin/activate
   python library_update/install.py
4. Restart using your existing Start-Laboratory.command.

The installer downloads the original historical books on your Mac. It checks the
first independent run (20261212-212038-3d323a/records.json), validates that its
78 selected texts match the existing 199-entry corpus, restores their original
inclusion flags, keeps existing annotation fields and settings, and backs up the
old code and draft before installing the updated interface. If the archive is
missing or doesn't match, it stops instead of guessing. If the original code was
customised, it also stops. Nothing is retrained. Existing adapters and runs are
not edited. Re-running after a successful install does not reset selections.

NEW LIBRARY
Five historical sources, each downloaded to corpus/expanded_sources as an
original text file. The importer screens complete paragraphs/stanzas with
source-specific keyword filters, excludes obvious editorial material and some
military/violent terms, deduplicates within each source, and excludes passages
outside 16–220 words. It is an initial candidate filter, not a human-curated
anthology. Review passages before selecting them. Candidate counts depend on the
actual downloaded editions; the importer reports the totals. Some passages may
still contain outdated attitudes, partial context or unhelpful narrative.
Original text is retained; line wrapping of prose is normalised. Verse line
breaks are retained. The source manifest records book links and SHA256 hashes.
New records have stable content-based IDs and deterministic train/valid/test
assignments (roughly 80/10/10). Original assignments remain unchanged.

MIXED TRAINING MODE
Old selected riddles: Information: ORIGINAL ANSWER\nRiddle:\nTEXT
New selected passages without personal association: Riddle:\nTEXT
New selected passages with personal association: Information: ASSOCIATION\nRiddle:\nTEXT
No artificial answers are invented. The shared Riddle: label is intentional so
the existing generation prompt can be used; it may broaden generation beyond
traditional riddles. Identity mode excludes new passages without original
answers. Literary mode uses all selected passages without information. Personal
mode includes only selected records with an association. Preview actual dataset
before training. New items start excluded. Source-filtered include/exclude and
previous/next controls are available.

TESTING
Python and JavaScript syntax checked. Tested installation and dataset preparation
using the original historical corpus with a simulated archived 78-item selection
and synthetic download fixtures; these fixtures are NOT included in this package.
Full downloads and local training require verification on the Mac. This update
contains code, not the downloaded books themselves.
