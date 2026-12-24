"""Run on the Mac from riddle_training; no MLX training is started."""
from pathlib import Path
import hashlib, json, re, shutil, sys, time, urllib.request
ROOT=Path(__file__).resolve().parent.parent
HERE=Path(__file__).resolve().parent
ARCH=ROOT/'lab_runs'
TARGET=ROOT/'training_lab'
RUN='20261212-212038-3d323a'
SOURCES=[
(13,'The Hunting of the Snark — Lewis Carroll','Absurd quests','1876',r'\b(seek|sought|hunt|hunting|map|chart|search|pursue|pursued|direction|where|signs|care|creature)\b'),
(65993,'Scouting for Boys — Robert Baden-Powell','Observation','1908',r'\b(notice|observe|observation|shop window|remember|landmark|footprints|tracks|track|signs|listen|smell)\b'),
(23667,'Woodland Tales — Ernest Thompson Seton','Natural clues','1921',r'\b(track|tracks|trail|treasure|clue|sign|signs|notice|observe|look|find|search|hidden|hide|footprints)\b'),
(16599,'School, Church, and Home Games — George O. Draper','Discovery games','1921',r'\b(treasure|trail|tracking|observation|observe|notice|hidden|hide|find|search|map|landmark)\b'),
(382,'Edinburgh: Picturesque Notes — Robert Louis Stevenson','Urban literature','1878',r'\b(street|streets|window|windows|alley|alleys|bridge|shadow|shadows|church|steps|door|doors|corner|corners|view|look|walk|architecture)\b')]
EXCLUDE=re.compile(r'\b(weapon|weapons|rifle|rifles|revolver|shoot|shooting|gun|guns|bayonet|enemy|enemies|military|battle|soldier|soldiers|warfare|kill|killing|poison|poisonous|trap|trapping|steal|stealing|trespass)\b',re.I)

def load(p): return json.loads(p.read_text(encoding='utf-8'))
def write(p,obj):
    tmp=p.with_name(p.name+'.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
def jlines(p): return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def sha(b): return hashlib.sha256(b).hexdigest()
def get_source(n, cache):
    p=cache/f'pg{n}.txt'
    if p.exists(): raw=p.read_bytes()
    else:
        err=[]
        for url in (f'https://www.gutenberg.org/cache/epub/{n}/pg{n}.txt',f'https://www.gutenberg.org/ebooks/{n}.txt.utf-8'):
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'Hurricane Literary Research (local text import)'})
                with urllib.request.urlopen(req,timeout=45) as r: raw=r.read(8_000_000)
                if b'START OF' not in raw or b'END OF' not in raw: raise ValueError('Missing book markers')
                p.write_bytes(raw); break
            except Exception as e: err.append(str(e))
        else: raise RuntimeError(f'Could not download book {n}: {err}. Download its Plain Text UTF-8 edition manually into {p}, then rerun.')
    text=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
    a=re.search(r'\*\*\*\s*START OF (?:THE |THIS )?PROJECT GUTENBERG EBOOK[^\n]*?\*\*\*',text,re.I)
    b=re.search(r'\*\*\*\s*END OF (?:THE |THIS )?PROJECT GUTENBERG EBOOK[^\n]*?\*\*\*',text,re.I)
    if not a or not b or a.end()>=b.start(): raise ValueError(f'Unexpected Gutenberg text structure: {p}')
    return text[a.end():b.start()],sha(raw)

def extract(n,body,pattern):
    # Poetry is kept as stanzas, prose as complete paragraphs; no invented sentences.
    if n==13:
        start=re.search(r'(?im)^\s*Fit the First\s*\n\s*THE LANDING\s*$',body)
        if start: body=body[start.end():]
    seen=set(); result=[]
    for i,block in enumerate(re.split(r'\n[ \t]*\n+',body),1):
        t=block.strip()
        if not t or re.search(r'\[(?:illustration|image|footnote|transcriber)[^\]]*\]|Project Gutenberg|www\.|https?://|copyright|all rights reserved',t,re.I): continue
        if n!=13: t=re.sub(r'\s+',' ',t)
        else: t='\n'.join(x.strip() for x in t.splitlines())
        w=len(t.split())
        if not (16<=w<=220) or not re.search(pattern,t,re.I) or EXCLUDE.search(t): continue
        # Exclude table-of-contents-like entries, editorial fragments, and raw tables.
        if not re.search(r'[.!?][”’\"\']?$',t) or sum(c.isdigit() for c in t)>max(6,len(t)*.04): continue
        key=re.sub(r'\W+','',t.lower())
        if key in seen: continue
        seen.add(key); result.append((i,t))
    return result

def main():
    if not (TARGET/'lab.py').is_file(): raise RuntimeError('Place library_update inside the existing riddle_training folder.')
    if (ROOT/'corpus'/'expanded_library.json').exists() and all((TARGET/n).read_bytes()==(HERE/n).read_bytes() for n in ('lab.py','index.html')):
        print('Library update already installed. No existing selections changed.'); return
    p=ROOT/'translation_v3_provenance.jsonl'
    if not p.exists(): p=ROOT/'translation_v3'/p.name
    original=jlines(p)
    if len(original)!=199: raise ValueError('Expected the original 199-entry corpus; stopping without changing selection.')
    records=load(ARCH/RUN/'records.json')
    selected={str(r['id']) for r in records}
    if len(selected)!=78: raise ValueError(f'Expected 78 selected historical entries, archive contains {len(selected)}. No selection changed.')
    for r in records:
        i=int(r['id']); o=original[i]
        if (r['source'],r['number'],r['text'],r['split'])!=(o['source'],o['number'],o['text'],o['split']): raise ValueError('Archived IDs no longer match the historical corpus. No changes made.')
    draft_path=ARCH/'draft.json'; draft=load(draft_path) if draft_path.exists() else {'edits':{},'priorities':[3,4,3,5,4,5,2]}
    if any(load(p).get('status')=='running' for p in ARCH.glob('*/manifest.json')): raise RuntimeError('A run is marked running. Finish it before updating.')
    # Keep any local edits to annotations and settings; restore only inclusion flags from the first run.
    edits=draft.setdefault('edits',{})
    for i in range(len(original)): edits.setdefault(str(i),{})['include']=str(i) in selected
    cache=ROOT/'corpus'/'expanded_sources'; cache.mkdir(parents=True,exist_ok=True)
    additions=[]; source_meta=[]
    for n,title,category,year,pattern in SOURCES:
        print('Reading',title,flush=True)
        body,digest=get_source(n,cache); items=extract(n,body,pattern)
        if len(items)<3: raise RuntimeError(f'Only {len(items)} candidates from {title}. No library update installed; inspect downloaded edition.')
        for i,t in items:
            ident=f'extra-{n}-{sha(t.encode())[:20]}'
            # Hold out each source's candidates deterministically, independently of old splits.
            k=int(sha(ident.encode())[:8],16)%10; split='train' if k<8 else 'valid' if k==8 else 'test'
            additions.append(dict(id=ident,source=title,number=i,text=t,split=split,answer='',category=category,year=year,url=f'https://www.gutenberg.org/ebooks/{n}',kind='excerpt'))
            edits.setdefault(ident,{'include':False})
        source_meta.append(dict(title=title,year=year,category=category,url=f'https://www.gutenberg.org/ebooks/{n}',sha256=digest,candidates=len(items)))
        print(f'  {len(items)} candidates (not automatically included)',flush=True)
    # Verify original program hasn't been edited; never silently overwrite a customised interface.
    hashes=load(HERE/'file_hashes.json')
    for name in ('lab.py','index.html'):
        current=sha((TARGET/name).read_bytes()); new=sha((HERE/name).read_bytes())
        if current not in (hashes[name],new): raise RuntimeError(f'{name} has been customised since the original laboratory. No changes installed. Back up or send the current file for a compatible patch.')
    backup=ROOT/'library_backups'/time.strftime('%Y%m%d-%H%M%S'); backup.mkdir(parents=True,exist_ok=False)
    for p in (TARGET/'lab.py',TARGET/'index.html',draft_path,ROOT/'corpus'/'expanded_library.json',ROOT/'corpus'/'expanded_library_sources.json'):
        if p.exists(): shutil.copy2(p,backup/p.name)
    write(ROOT/'corpus'/'expanded_library.json',additions)
    write(ROOT/'corpus'/'expanded_library_sources.json',source_meta)
    write(draft_path,draft)
    for name in ('lab.py','index.html'): shutil.copy2(HERE/name,TARGET/name)
    print(f'Installed. Original selection restored: {len(selected)} included, {199-len(selected)} excluded. New candidates: {len(additions)}. Backup: {backup}')
    print('Restart the laboratory. Select Mixed mode to combine your original riddles with newly selected excerpts.')
if __name__=='__main__':
    try: main()
    except Exception as e: print('UPDATE STOPPED:',e,file=sys.stderr); sys.exit(1)
