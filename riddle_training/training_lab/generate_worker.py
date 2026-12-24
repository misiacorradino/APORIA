import sys,json,gc
from pathlib import Path
from mlx_lm import load,generate
from mlx_lm.sample_utils import make_sampler
import mlx.core as mx
p=Path(sys.argv[1]); m=json.loads((p/'manifest.json').read_text()); root=p.parent.parent
with (p/'outputs.jsonl').open('w') as f:
    for name in m['models']:
        print('Loading',name,flush=True)
        model,tok=load('Xylolabs/Qwen3-4B-Base-MLX-4bit',adapter_path=None if name=='Original' else str(root/'adapters'/name))
        for seed in m['seeds']:
            mx.random.seed(seed)
            output=generate(model,tok,prompt=m['prompt'],sampler=make_sampler(temp=m['temperature']),max_tokens=m['tokens'],verbose=False)
            r={'model':name,'seed':seed,'output':output}; f.write(json.dumps(r,ensure_ascii=False)+'\n'); f.flush(); print(name,seed,output,flush=True)
        del model,tok; gc.collect(); mx.clear_cache()
