"""Registry for separately installed 4-bit MLX community fine-tunes."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "community_models"
MODELS = {
    "ArityFlow RolePlay": ("arityflow-4bit", "ArityFlow/ArityFlow-Qwen3-4B-Instruct-2507-RolePlay"),
    "RP Mahou": ("mahou-4bit", "Pranavz/qwen-4b-2507-rp-mahou"),
}

def model_path(name):
    return ROOT / MODELS[name][0]

def ready(name):
    p = model_path(name)
    try:
        provenance = json.loads((p/"aporia-source.json").read_text())
        config = json.loads((p/"config.json").read_text())
        return (provenance["repo"] == MODELS[name][1]
                and config["model_type"] == "qwen3"
                and "model_file" not in config
                and config.get("quantization", {}).get("bits") == 4
                and any(p.glob("*.safetensors"))
                and (p/"tokenizer_config.json").is_file())
    except (OSError, ValueError, KeyError, TypeError):
        return False

def source(name):
    return MODELS[name][1]
