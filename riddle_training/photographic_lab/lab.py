import json, time, uuid, base64, io, gc, os
from pathlib import Path
from threading import Lock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT=Path(__file__).resolve().parent
ADAPTERS=ROOT.parent/'adapters'
ARCHIVE=ROOT/'runs'
VISION='mlx-community/Qwen3-VL-2B-Instruct-4bit'
BASE='Xylolabs/Qwen3-4B-Base-MLX-4bit'
LOCK=Lock()
loaded=None
kind=None

def models():
    return ['Original']+sorted(p.name for p in ADAPTERS.glob('*') if p.is_dir() and (p/'adapters.safetensors').is_file() and (p/'adapter_config.json').is_file())

def unload():
    global loaded,kind
    loaded=None;kind=None;gc.collect()
    import mlx.core as mx
    mx.clear_cache()

def translate(d):
    global loaded,kind
    from PIL import Image,ImageOps
    from mlx_vlm import load,generate
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config
    raw=base64.b64decode(d['image'].split(',',1)[1],validate=True)
    if len(raw)>15_000_000: raise ValueError('Image exceeds 15 MB')
    img=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB');img.thumbnail((1280,1280))
    run=ARCHIVE/uuid.uuid4().hex;run.mkdir(parents=True)
    (run/'original.bin').write_bytes(raw);img.save(run/'photo.jpg',quality=92)
    t=time.monotonic()
    if kind!='vision':
        unload();model,processor=load(VISION);loaded=(model,processor,load_config(VISION));kind='vision'
    model,processor,config=loaded
    prompt=d['prompt'].strip()
    if not prompt: raise ValueError('Enter a visual prompt')
    formatted=apply_chat_template(processor,config,prompt,num_images=1)
    result=generate(model,processor,formatted,[str(run/'photo.jpg')],max_tokens=256,temperature=0.1,verbose=False)
    caption=result.text if hasattr(result,'text') else str(result)
    record={'id':run.name,'model':VISION,'prompt':prompt,'caption':caption.strip(),'seconds':round(time.monotonic()-t,2),'time':time.strftime('%Y-%m-%d %H:%M:%S'),'visual_temperature':0.1,'visual_max_tokens':256,'processed_image':'photo.jpg'}
    (run/'translation.json').write_text(json.dumps(record,indent=2,ensure_ascii=False))
    return record

def compare(d):
    global loaded,kind
    import mlx.core as mx
    from mlx_lm import load,stream_generate
    from mlx_lm.sample_utils import make_sampler
    name=d['model'];seed=int(d['seed']);temp=float(d['temperature']);limit=int(d['tokens'])
    if name not in models(): raise ValueError('Unknown model')
    if not 0<=temp<=2 or not 1<=limit<=500 or not 0<=seed<2**32: raise ValueError('Invalid generation settings')
    prompts=d['prompts'];run=ARCHIVE/d['id']
    if not isinstance(d['id'],str) or len(d['id'])!=32 or any(c not in '0123456789abcdef' for c in d['id']) or not (run/'translation.json').is_file(): raise ValueError('Translate a photograph first')
    if not 1<=len(prompts)<=8: raise ValueError('Choose 1–8 prompts')
    t=time.monotonic()
    if kind!=('text',name):
        unload();loaded=load(BASE,adapter_path=None if name=='Original' else str(ADAPTERS/name));kind=('text',name)
    model,tokenizer=loaded
    load_seconds=round(time.monotonic()-t,2);results=[]
    for p in prompts:
        prompt=p['prompt'];mx.random.seed(seed);t=time.monotonic();out=''
        stream=stream_generate(model,tokenizer,prompt=prompt,max_tokens=limit,sampler=make_sampler(temp=temp))
        try:
            for token in stream: out+=token.text
        finally: stream.close()
        results.append({'label':p['label'],'prompt':prompt,'output':out,'seconds':round(time.monotonic()-t,2)})
    record={'model':name,'base':BASE,'seed':seed,'temperature':temp,'tokens':limit,'load_seconds':load_seconds,'results':results,'caption_used':d.get('caption',''),'time':time.strftime('%Y-%m-%d %H:%M:%S')}
    path=run/('comparison-'+uuid.uuid4().hex+'.json');path.write_text(json.dumps(record,indent=2,ensure_ascii=False));record['file']=str(path)
    return record

class Handler(BaseHTTPRequestHandler):
    def send(self,data,status=200,typ='application/json'):
        b=json.dumps(data,ensure_ascii=False).encode() if typ=='application/json' else data
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=='/': self.send((ROOT/'index.html').read_bytes(),typ='text/html; charset=utf-8')
        elif self.path=='/models': self.send(models())
        else: self.send({'error':'Not found'},404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length',0))
            if n>22_000_000: raise ValueError('Request too large')
            d=json.loads(self.rfile.read(n))
            with LOCK:
                if self.path=='/translate': result=translate(d)
                elif self.path=='/compare': result=compare(d)
                else: raise ValueError('Unknown endpoint')
            self.send(result)
        except Exception as e:
            import traceback;traceback.print_exc();self.send({'error':str(e)},400)

if __name__=='__main__':
    ARCHIVE.mkdir(exist_ok=True)
    print('Photographic Translation Laboratory: http://127.0.0.1:8004',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8004),Handler).serve_forever()
