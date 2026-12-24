"""Private companion comparison lab; shares the previously installed models."""
import gc
import json
import re
import time
from pathlib import Path
from threading import Lock
from uuid import uuid4
from fastapi import FastAPI, Body, HTTPException
from fastapi.responses import FileResponse
import community

HERE=Path(__file__).resolve().parent
ARCHIVE=HERE/"runs"
LOCK=Lock()
loaded=(None,None,None)
app=FastAPI(title="Aporia Companion Laboratory")
COMPANIONS={
    "Twins":"Look for duality, contrast, pairs, resemblance and unexpected associations. Speak as two curious companions with a shared voice.",
    "Storyteller":"Notice traces, objects, inscriptions and possible connections to the unfolding fictional story. Speak as a curious teller of tales.",
    "Bird":"Notice perspectives, shapes, positions, relationships and overlooked details. Speak as an observant, playful bird."
}
def models():
    return [n for n in community.MODELS if community.ready(n)]
def clean(x,limit=12000):
    if not isinstance(x,str) or len(x)>limit: raise ValueError("Invalid or overly long text.")
    return x.strip()
def folder(run):
    if not isinstance(run,str) or not re.fullmatch(r"[a-f0-9]{32}",run): raise ValueError("Invalid run.")
    p=ARCHIVE/run
    if not p.is_dir(): raise ValueError("Start a test first.")
    return p
def write(p,x):
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False))
    tmp.replace(p)
def make_prompt(d):
    companion=d["companion"]
    if companion not in COMPANIONS: raise ValueError("Choose a companion.")
    riddle=clean(d["riddle"],4000)
    geo=clean(d["geography"],4000)
    stage=clean(d["stage"],100)
    mode=clean(d["mode"],100)
    if not riddle or not geo or not stage or not mode: raise ValueError("Enter a riddle, geography, journey and stage.")
    personality=clean(d.get("personality",""),3000) or COMPANIONS[companion]
    premise=clean(d.get("premise",""))
    memory=clean(d.get("memory",""))
    return (
        f"You are the traveller's companion in Aporia, a lighthearted fictional walking game. "
        f"You are The {companion}. Character and method: {personality}\n\n"
        "The traveller has explicitly asked for help interpreting a machine-generated riddle. "
        "Offer ONE concrete, short investigative hint in your own character voice, in one or two sentences. "
        "Suggest something observable or a relationship or operation (count, compare, look for a resemblance, notice a contrast). "
        "Connect your suggestion to the actual riddle and stage, using the supplied geography and discoveries when relevant. "
        "Keep multiple interpretations possible: do not solve the riddle, rewrite it, reveal a definitive answer, or invent real-world landmarks. "
        "Keep the hint playful and unusual, not a generic motivational remark. "
        "Only suggest safe observation from public, accessible places; no trespass, unsafe actions, or interaction with strangers required. "
        "Return only the hint, no narration of your own actions, headings or explanation.\n\n"
        f"Journey: {mode} | Current investigation: {stage}\n"
        f"Geographical context: {geo}\n"
        f"Fictional premise: {premise or '(none supplied)'}\n"
        f"Earlier photographic discoveries: {memory or '(none supplied)'}\n"
        f"Original riddle (unchanged): {riddle}\n\n"
        "Traveller: Can you give me a hint?"
    )
def get_model(name):
    global loaded
    if name not in models(): raise ValueError("This model is not installed.")
    if loaded[0]!=name:
        loaded=(None,None,None);gc.collect()
        from mlx_lm import load
        model,tokenizer=load(str(community.model_path(name)))
        loaded=(name,model,tokenizer)
    return loaded[1:]
def run_hint(d,prompt):
    import mlx.core as mx
    from mlx_lm import stream_generate
    from mlx_lm.sample_utils import make_sampler,make_logits_processors
    name=d["model"]
    seed=int(d.get("seed",63));temp=float(d.get("temperature",.7))
    limit=int(d.get("tokens",90));penalty=float(d.get("penalty",1.1))
    if not (0<=seed<2**32 and 0<=temp<=2 and 1<=limit<=300 and 1<=penalty<=1.5): raise ValueError("Invalid generation settings.")
    start=time.perf_counter()
    model,tokenizer=get_model(name)
    formatted=tokenizer.apply_chat_template([{"role":"user","content":prompt}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    load_seconds=round(time.perf_counter()-start,2)
    mx.random.seed(seed)
    t=time.perf_counter()
    raw=""; count=0
    stream=stream_generate(model,tokenizer,prompt=formatted,max_tokens=limit,sampler=make_sampler(temp=temp),logits_processors=make_logits_processors(repetition_penalty=penalty,repetition_context_size=64) if penalty>1 else [])
    try:
        for response in stream:
            raw+=response.text
            count=response.generation_tokens
    finally: stream.close()
    out=raw.strip()
    # Do not silently edit or replace the model's hint; flag incomplete output.
    return {"model":name,"source":community.source(name),"revision":json.loads((community.model_path(name)/"aporia-source.json").read_text()).get("revision"),
            "companion":d["companion"],"settings":{"seed":seed,"temperature":temp,"tokens":limit,"penalty":penalty},
            "content_prompt":prompt,"prompt":formatted,"raw_generated":raw,"hint":out,"tokens":count,
            "complete":bool(re.search(r'[.!?]["”\'’]*$',out)),"generation_seconds":round(time.perf_counter()-t,2),
            "load_seconds":load_seconds,"total_seconds":round(time.perf_counter()-start,2)}

@app.get("/")
def index(): return FileResponse(HERE/"index.html")
@app.get("/api/config")
def config(): return {"models":models(),"companions":COMPANIONS}
@app.post("/api/new")
def new():
    run=uuid4().hex;(ARCHIVE/run).mkdir(parents=True)
    return {"run":run}
@app.post("/api/preview")
def preview(d:dict=Body(...)):
    try: return {"prompt":make_prompt(d)}
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
@app.post("/api/hint")
def hint(d:dict=Body(...)):
    try:
        p=folder(d["run"]);prompt=make_prompt(d)
        with LOCK:
            record=run_hint(d,prompt)
            record["id"]=uuid4().hex;record["input"]={k:d.get(k) for k in ("riddle","geography","stage","mode","premise","memory","personality")}
            write(p/("hint-"+record["id"]+".json"),record)
        return record
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Generation failed: {e}")
@app.post("/api/save")
def save(d:dict=Body(...)):
    try:
        p=folder(d["run"])
        if len(json.dumps(d,ensure_ascii=False))>5_000_000: raise ValueError("Archive too large.")
        with LOCK: write(p/"comparison.json",d)
        return {"saved":True}
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8009)
