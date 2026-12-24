"""Run on the Mac; download and convert one or both models, without changing adapters."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import community

def install(name):
    if community.ready(name):
        print(f"{name}: already installed, skipping.", flush=True)
        return
    root = community.ROOT
    root.mkdir(parents=True, exist_ok=True)
    target = community.model_path(name)
    if target.exists():
        raise RuntimeError(f"{target} exists but is not a verified installation. Rename it before trying again; nothing has been deleted.")
    # Conservative reserve for source weights, converted weights and overhead.
    from huggingface_hub.constants import HF_HUB_CACHE
    cache = Path(HF_HUB_CACHE).expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    free = min(shutil.disk_usage(root).free, shutil.disk_usage(cache).free)
    print(f"Free space available: {free / 1e9:.1f} GB. Approximately 8 GB source weights + 2.3 GB converted weights per model.", flush=True)
    if free < 15e9:
        raise RuntimeError("Less than 15 GB free. Free some space before starting another conversion.")
    from huggingface_hub import snapshot_download
    repo = community.source(name)
    print(f"Downloading {name} from {repo} ...", flush=True)
    # No repository Python code or original adapter weights are needed.
    snap = Path(snapshot_download(repo_id=repo, allow_patterns=["*.json","*.safetensors","*.jinja","*.txt","*.model"], ignore_patterns=["lora/*","*/adapter*","*.py"]))
    cfg = json.loads((snap/"config.json").read_text())
    if cfg.get("model_type") != "qwen3" or "model_file" in cfg:
        raise RuntimeError("Unexpected model architecture or custom model code. Conversion stopped.")
    with tempfile.TemporaryDirectory(prefix=".install-", dir=root) as work:
        out = Path(work)/"converted"
        print(f"Converting {name} to MLX 4-bit...", flush=True)
        subprocess.run([sys.executable,"-m","mlx_lm","convert","--hf-path",str(snap),"-q","--q-bits","4","--mlx-path",str(out)],check=True)
        cfg = json.loads((out/"config.json").read_text())
        if cfg.get("model_type")!="qwen3" or cfg.get("quantization",{}).get("bits")!=4 or not any(out.glob("*.safetensors")) or not (out/"tokenizer_config.json").is_file():
            raise RuntimeError("Converted files did not pass the expected 4-bit model checks.")
        print("Checking that the converted model loads and has a chat template...", flush=True)
        subprocess.run([sys.executable,"-c","from mlx_lm import load; import sys; m,t=load(sys.argv[1]); print(t.apply_chat_template([{'role':'user','content':'Hello'}],tokenize=False,add_generation_prompt=True))",str(out)],check=True)
        (out/"aporia-source.json").write_text(json.dumps({"repo":repo,"revision":snap.name,"bits":4},indent=2))
        if target.exists():
            raise RuntimeError("Destination already exists; no files overwritten.")
        out.rename(target)
    print(f"{name} installed successfully: {target}", flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("choice",choices=["arityflow","mahou","both","status"])
    args=p.parse_args()
    try:
        names=list(community.MODELS)
        if args.choice=="status":
            for name in names: print(f"{name}: {'installed' if community.ready(name) else 'not installed'}")
        else:
            for name in names if args.choice=="both" else [names[0 if args.choice=="arityflow" else 1]]:
                install(name)
    except (Exception, KeyboardInterrupt) as e:
        print(f"Installation stopped: {e}",file=sys.stderr)
        sys.exit(1)
