
import csv

from mlx_vlm import load
from mlx_vlm.generate import stream_generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config

MODEL = "mlx-community/Qwen3-VL-4B-Instruct-4bit"

# Load the same model as before
model, processor = load(MODEL)
config = load_config(MODEL)

# Keep the same test prompt and parameters
prompt = apply_chat_template(
    processor,
    config,
    "Describe what is visibly present in this photograph.",
    num_images=1
)

tokenizer = processor.tokenizer
generated_ids = []

# Record tokens as the model generates them
with open("tokens.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["step", "token_id", "token_piece"])

    for step, result in enumerate(
        stream_generate(
            model,
            processor,
            prompt,
            image="photo.jpg",
            max_tokens=150,
            temperature=0
        ),
        start=1
    ):
        token_id = int(result.token)
        token_piece = tokenizer.convert_ids_to_tokens(token_id)

        generated_ids.append(token_id)
        writer.writerow([step, token_id, token_piece])

        print(step, token_id, repr(token_piece))

# Reconstruct the generated language
narration = tokenizer.decode(
    generated_ids,
    skip_special_tokens=True
)

with open("narration.txt", "w", encoding="utf-8") as file:
    file.write(narration)

print("\nGENERATED TEXT:\n")
print(narration)
print("\nSaved tokens.csv and narration.txt")
