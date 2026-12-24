from mlx_lm import load, generate
from mlx_lm.sample_utils import make_sampler
import mlx.core as mx
from pathlib import Path
import json
import gc

MODEL = "Xylolabs/Qwen3-4B-Base-MLX-4bit"

MODELS = {
    "Original": None,
    "Riddles V1": "./adapters/riddles_v1",
    "Riddles V2": "./adapters/riddles_v2",
    "Translation V3": "./adapters/translation_v3"
}

INPUTS = {
    "Identity": "Window.",
    "Physical": "Transparent. Rectangular. Cold. Reflective.",
    "Abstract": "Absence. Memory. Resistance.",
    "Geographical": "Eindhoven. Markt. Rechtestraat."
}

SEEDS = [42, 123, 456]
TEMPERATURE = 0.9
MAX_TOKENS = 200

Path("results").mkdir(exist_ok=True)

with open("results/translation_comparison.txt", "w") as readable, \
     open("results/translation_comparison.jsonl", "w") as archive:

    for name, adapter in MODELS.items():

        print(f"\nLoading {name}...\n")

        model, tokenizer = load(
            MODEL,
            adapter_path=adapter
        )

        for category, information in INPUTS.items():

            prompt = f"Information: {information}\nRiddle:\n"

            for seed in SEEDS:

                mx.random.seed(seed)

                output = generate(
                    model,
                    tokenizer,
                    prompt=prompt,
                    sampler=make_sampler(temp=TEMPERATURE),
                    max_tokens=MAX_TOKENS,
                    verbose=False
                )

                result = {
                    "model": name,
                    "category": category,
                    "seed": seed,
                    "temperature": TEMPERATURE,
                    "max_tokens": MAX_TOKENS,
                    "prompt": prompt,
                    "output": output
                }

                text = (
                    f"\n{'=' * 50}\n"
                    f"MODEL: {name}\n"
                    f"TEST: {category}\n"
                    f"SEED: {seed}\n\n"
                    f"INPUT:\n{prompt}\n"
                    f"OUTPUT:\n{output}\n"
                )

                print(text)
                readable.write(text)
                archive.write(
                    json.dumps(result, ensure_ascii=False) + "\n"
                )

                readable.flush()
                archive.flush()

        del model, tokenizer
        gc.collect()
        mx.clear_cache()

print("\nAll experiments completed.")
