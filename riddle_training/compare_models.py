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
    "Riddles V2": "./adapters/riddles_v2"
}

PROMPTS = {
    "Literary": "Riddle:\n",

    "Geographical": (
        "Eindhoven. 800 metres. 15 minutes.\n"
        "Riddle:\n"
    ),

    "Photographic": (
        "Stone. Wood. Shadow. Reflection.\n"
        "Riddle:\n"
    )
}

SEEDS = [42, 123, 456]
TEMPERATURE = 0.9
MAX_TOKENS = 200

Path("results").mkdir(exist_ok=True)

with open("results/comparison.jsonl", "w") as archive, \
     open("results/comparison.txt", "w") as readable:

    for name, adapter in MODELS.items():

        print(f"\nLoading {name}...\n")

        model, tokenizer = load(
            MODEL,
            adapter_path=adapter
        )

        for test, prompt in PROMPTS.items():

            for seed in SEEDS:

                mx.random.seed(seed)

                output = generate(
                    model,
                    tokenizer,
                    prompt=prompt,
                    sampler=make_sampler(
                        temp=TEMPERATURE
                    ),
                    max_tokens=MAX_TOKENS,
                    verbose=False
                )

                result = {
                    "model": name,
                    "test": test,
                    "seed": seed,
                    "temperature": TEMPERATURE,
                    "max_tokens": MAX_TOKENS,
                    "prompt": prompt,
                    "output": output
                }

                text = (
                    f"\n{'=' * 50}\n"
                    f"MODEL: {name}\n"
                    f"TEST: {test}\n"
                    f"SEED: {seed}\n"
                    f"\nINPUT:\n{prompt}\n"
                    f"\nOUTPUT:\n{output}\n"
                )

                print(text)

                archive.write(
                    json.dumps(result, ensure_ascii=False)
                    + "\n"
                )

                readable.write(text)

                archive.flush()
                readable.flush()

        del model, tokenizer
        gc.collect()
        mx.clear_cache()

print("\nAll experiments completed.")
print("Results saved in the results folder.")