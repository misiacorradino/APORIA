from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json, subprocess, sys, threading, time, uuid, re, os, shlex, math, random
ROOT=Path(__file__).resolve().parent.parent
HERE=Path(__file__).resolve().parent
ARCH=ROOT/'lab_runs'; ARCH.mkdir(exist_ok=True)
MODEL='Xylolabs/Qwen3-4B-Base-MLX-4bit'
PRIORITIES=[3,4,3,5,4,5,2]
lock=threading.Lock(); active=None

def readj(p): return json.loads(p.read_text())
def writej(p,v):
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2)); tmp.replace(p)
def lines(p): return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def corpus():
    p=ROOT/'translation_v3_provenance.jsonl'
    if not p.exists(): p=ROOT/'translation_v3'/p.name
    if not p.exists(): raise ValueError('Translation V3 provenance file not found. Copy it into riddle_training first.')
    base=[dict(id=str(i),source=r['source'],number=r['number'],text=r['text'],split=r['split'],answer=r['original_answer'],kind='riddle') for i,r in enumerate(lines(p))]
    extra=ROOT/'corpus'/'expanded_library.json'
    return base+(readj(extra) if extra.exists() else [])
def draft():
    p=ARCH/'draft.json'; return readj(p) if p.exists() else {'edits':{},'priorities':PRIORITIES}
def adapters():
    return ['Original']+[p.name for p in sorted((ROOT/'adapters').glob('*')) if p.is_dir() and (p/'adapters.safetensors').exists() and (p/'adapter_config.json').exists()]
def prepare(d):
    mode=d['mode']; edits=d.get('edits',{}); out={s:[] for s in ['train','valid','test']}; records=[]
    if mode not in ['literary','identity','personal','mixed']: raise ValueError('Unknown dataset mode')
    for r in corpus():
        e=edits.get(r['id'],{}); custom=e.get('association','').strip()
        if e.get('include',r.get('kind')!='excerpt')==False or (mode=='personal' and not custom) or (mode=='identity' and not r['answer']): continue
        info=r['answer'] if mode=='identity' else custom
        if mode=='mixed': info=custom if r.get('kind')=='excerpt' else r['answer']
        text=('Riddle:\n' if mode=='literary' or (mode=='mixed' and not info) else f'Information: {info}\nRiddle:\n')+r['text']
        out[r['split']].append({'text':text}); records.append(dict(r,association=custom,tags=e.get('tags',''),note=e.get('note',''),training_text=text))
    return out,records

def settings(d):
    s=d['settings']; bounds={'iters':(1,5000),'layers':(1,36),'batch':(1,8),'seq':(64,4096),'seed':(0,2147483647)}
    a={k:int(s[k]) for k in bounds}
    for k,(lo,hi) in bounds.items():
        if not lo<=a[k]<=hi: raise ValueError(f'{k} must be {lo}–{hi}')
    a['lr']=float(s['lr'])
    if not math.isfinite(a['lr']) or not 1e-8<=a['lr']<=.01: raise ValueError('Invalid learning rate')
    return a

def start_job(kind,d):
    global active
    with lock:
        if active and active.poll() is None: raise ValueError('A lab job is already running.')
        ident=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
        folder=ARCH/ident; folder.mkdir()
        if kind=='train':
            out,records=prepare(d); s=settings(d)
            if any(len(v)<1 for v in out.values()) or min(len(out['train']),len(out['valid']))<s['batch']: raise ValueError('Include enough examples in each original split; train and validation must each have at least batch size examples.')
            name='lab_'+ident; target=ROOT/'adapters'/name; data=folder/'data'; data.mkdir()
            for k,v in out.items(): (data/f'{k}.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in v))
            writej(folder/'records.json',records)
            cmd=[sys.executable,'-u','-m','mlx_lm','lora','--model',MODEL,'--train','--fine-tune-type','lora','--data',str(data),'--adapter-path',str(target),'--batch-size',str(s['batch']),'--num-layers',str(s['layers']),'--iters',str(s['iters']),'--learning-rate',str(s['lr']),'--max-seq-length',str(s['seq']),'--steps-per-report','10','--steps-per-eval',str(min(50,s['iters'])),'--val-batches',str(max(1,min(20,len(out['valid'])//s['batch']))),'--save-every',str(min(100,s['iters'])),'--grad-checkpoint','--seed',str(s['seed'])]
            meta={'kind':kind,'adapter':name,'counts':{k:len(v) for k,v in out.items()},'settings':s,'mode':d['mode'],'priorities':d.get('priorities',PRIORITIES)}
        else:
            names=d['models']; seeds=[int(x) for x in d['seeds']]; temp=float(d['temperature']); tokens=int(d['tokens']); prompt=d['prompt']
            if not names or any(x not in adapters() for x in names) or not seeds or len(seeds)>10 or any(not 0<=x<2**31 for x in seeds) or not 0<=temp<=2 or not 1<=tokens<=1000 or not prompt.strip(): raise ValueError('Invalid evaluation settings')
            meta={'kind':kind,'models':names,'seeds':seeds,'temperature':temp,'tokens':tokens,'prompt':prompt,'priorities':d.get('priorities',PRIORITIES)}
            cmd=[sys.executable,'-u',str(HERE/'generate_worker.py'),str(folder)]
        meta.update(id=ident,command=shlex.join(cmd),status='running'); writej(folder/'manifest.json',meta)
        with open(folder/'log.txt','w') as log:
            try: active=subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONUNBUFFERED='1'))
            except Exception:
                meta['status']='failed'; writej(folder/'manifest.json',meta); raise
        proc=active
        def finish():
            code=proc.wait(); meta['status']='completed' if code==0 else 'failed'; meta['exit_code']=code; writej(folder/'manifest.json',meta)
        threading.Thread(target=finish,daemon=True).start()
        return meta

def runs():
    return [readj(p) for p in sorted(ARCH.glob('*/manifest.json'),reverse=True)]
def folder_for(i):
    if not re.fullmatch(r'\d{8}-\d{6}-[a-f0-9]{6}',i): raise ValueError('Invalid run ID')
    return ARCH/i
class Handler(BaseHTTPRequestHandler):
    def sendj(self,x,status=200):
        b=json.dumps(x,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        try:
            if self.path=='/':
                b=(HERE/'index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(b)
            elif self.path=='/api/init': self.sendj({'corpus':corpus(),'draft':draft(),'adapters':adapters(),'runs':runs()})
            elif self.path=='/api/runs': self.sendj({'runs':runs(),'adapters':adapters()})
            elif self.path.startswith('/api/run/'):
                p=folder_for(self.path.split('/')[-1]); self.sendj({'meta':readj(p/'manifest.json'),'log':(p/'log.txt').read_text(errors='replace')[-25000:] if (p/'log.txt').exists() else '', 'outputs':lines(p/'outputs.jsonl') if (p/'outputs.jsonl').exists() else [],'ratings':readj(p/'ratings.json') if (p/'ratings.json').exists() else {}})
            else: self.sendj({'error':'Not found'},404)
        except Exception as e: self.sendj({'error':str(e)},400)
    def do_POST(self):
        try:
            if self.headers.get('Origin') not in (None,'http://127.0.0.1:8003','http://localhost:8003'): raise ValueError('Local requests only')
            d=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if self.path=='/api/draft': writej(ARCH/'draft.json',d); self.sendj({'ok':True})
            elif self.path=='/api/preview':
                out,_=prepare(d); self.sendj({'counts':{k:len(v) for k,v in out.items()},'example':next(iter(out['train']),{})})
            elif self.path in ['/api/train','/api/generate']: self.sendj(start_job(self.path.split('/')[-1],d))
            elif self.path=='/api/rate': writej(folder_for(d['id'])/'ratings.json',d['ratings']); self.sendj({'ok':True})
            else: self.sendj({'error':'Not found'},404)
        except Exception as e: self.sendj({'error':str(e)},400)
if __name__=='__main__':
    # Previous processes may have been interrupted when the server stopped.
    for p in ARCH.glob('*/manifest.json'):
        m=readj(p)
        if m.get('status')=='running': m['status']='interrupted / verify log'; writej(p,m)
    print('Training Laboratory: http://127.0.0.1:8003',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8003),Handler).serve_forever()
