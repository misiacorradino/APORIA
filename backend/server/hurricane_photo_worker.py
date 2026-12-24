"""One-shot visual translator, run in the already-tested photographic_lab venv."""
import argparse
import json
import time
from pathlib import Path

VISION = 'mlx-community/Qwen3-VL-2B-Instruct-4bit'
PROMPT = ('Describe the visible objects, materials, colours, distinctive details and spatial relationships. '
          'Use short phrases. Maximum 50 words. Do not repeat information or interpret its meaning.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--original', type=Path)
    parser.add_argument('--processed', type=Path)
    parser.add_argument('--result', type=Path, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    from PIL import Image, ImageOps
    from mlx_vlm import load, generate
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config
    if not args.prepare:
        with Image.open(args.original) as im:
            img = ImageOps.exif_transpose(im).convert('RGB')
            img.thumbnail((1280, 1280))
            img.save(args.processed, quality=92)
    model, processor = load(VISION)
    config = load_config(VISION)
    load_seconds = time.monotonic() - started
    if args.prepare:
        record = {'model': VISION, 'load_seconds': round(load_seconds, 2), 'ready': True}
    else:
        formatted = apply_chat_template(processor, config, PROMPT, num_images=1)
        t = time.monotonic()
        result = generate(model, processor, formatted, [str(args.processed)],
                          max_tokens=256, temperature=0.1, verbose=False)
        caption = (result.text if hasattr(result, 'text') else str(result)).strip()
        if not caption:
            raise ValueError('The visual model returned an empty description.')
        record = {'model': VISION, 'prompt': PROMPT, 'formatted_prompt': formatted,
                  'caption': caption, 'visual_temperature': 0.1, 'visual_max_tokens': 256,
                  'load_seconds': round(load_seconds, 2), 'generation_seconds': round(time.monotonic()-t, 2),
                  'seconds': round(time.monotonic()-started, 2), 'processed_image': args.processed.name}
    args.result.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding='utf-8')

if __name__ == '__main__':
    main()
