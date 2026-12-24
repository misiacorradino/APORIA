# AI-Walk — local research environment

The layout separates the browser interface from the Python implementation while keeping the existing paths used by model training, adapters, and environments.

- `website/pages/index.html`: A Walk homepage, served at `/`.
- `website/pages/experiments/`: Hurricane 01 and 02.
- `website/pages/physical-walks/`: existing documented walk and its media.
- `website/pages/live/`: original live V1, linguistic V2, photographic V3.
- `website/pages/shared/`: navigation, styles, fonts and other JavaScript.
- `backend/server/`: FastAPI application, generation engines, photo worker, laboratory bridge, geographical test data and city notes.
- `riddle_training/training_lab/`: training interface and worker.
- `riddle_training/photographic_lab/`: photographic translation interface and separate Python environment.
- `riddle_training/adapters/`: shared trained adapters. All live models are discovered here at request time.
- `riddle_training/corpus/`, `data/`, `data_translation_v3/`: literary sources and datasets.
- `walk_results/`: private research archives.
- Root-level older scripts, photos, PDFs and token data are intentionally left in place until their dependencies are inspected.
- `website/website`: compatibility symlink to `backend/server`, so old terminal commands and desktop launchers still work. Do not edit duplicate paths separately.

Open `AI-Walk.code-workspace` in VS Code for named research areas. The existing navigation and URLs are unchanged. Edit the real HTML files under `website/pages`, not the old `website/website/static` path.

## Run locally

```sh
cd ~/Documents/AI-Walk
source .venv/bin/activate
cd backend/server
python -m uvicorn app:app --reload --port 8002
```

The existing `Start-AI-Walk.command` and `cd website/website` remain compatible. The Tailscale Serve address and port are unchanged. The laboratories still use ports 8003 and 8004 and the existing same-origin bridge. Keep Tailscale private.

## Publication

Do not publish the whole research directory automatically. GitHub Pages serves static files, not FastAPI, MLX models, training, or live photographic translation. The local homepage is not a standalone public website: its absolute `/static/` and `/api/` paths depend on the running backend. A public version should be prepared separately (for example `docs/index.html`), with relative links, selected research documentation and approved media. Live pages need either an explicit unavailable state or a separately hosted compatible backend.

The included `.gitignore` is a precaution, not a privacy audit. It does not untrack already committed files. Review all staged files, literary-source permissions, font licenses, photos and location data before publishing. Avoid uploading the virtual environments, private archives, model weights, raw GPS routes and private photographs. No public deployment is performed by this migration.
