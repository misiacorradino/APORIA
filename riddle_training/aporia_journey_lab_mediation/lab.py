"""Private, local Aporia journey comparison laboratory."""
import base64
import gc
import community
import json
import re
import sys
import time
import subprocess
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, Body, HTTPException
from fastapi.responses import FileResponse

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
SERVER = PROJECT / "backend" / "server"
ARCHIVE = HERE / "runs"
sys.path.insert(0, str(SERVER))
BASE = "Xylolabs/Qwen3-4B-Base-MLX-4bit"
ADAPTERS = PROJECT / "riddle_training" / "adapters"
PHOTO_PYTHON = PROJECT / "riddle_training" / "photographic_lab" / ".venv" / "bin" / "python"
PHOTO_WORKER = SERVER / "hurricane_photo_worker.py"
LOCK = Lock()
INSTRUCT = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
ALTERNATIVE = "Qwen3 Instruct (optional download)"
_loaded = (None, None, None)
ENDING = re.compile(r"[.!?][\"'”’»\)\]]*(?=\s|$)")
def complete(text):
    return bool(re.search(r"[.!?][\"'”’»\)\]]*$", text.strip()))

def is_chat(name):
    return name == ALTERNATIVE or name in community.MODELS

def source_model(name):
    return community.source(name) if name in community.MODELS else INSTRUCT if name == ALTERNATIVE else BASE

def get_model(name):
    global _loaded
    if _loaded[0] != name:
        _loaded = (None, None, None)
        gc.collect()
        from mlx_lm import load
        if name == ALTERNATIVE:
            model, tokenizer = load(INSTRUCT)
        elif name in community.MODELS:
            if not community.ready(name):
                raise ValueError("Install this community model first using Install-Models.command.")
            model, tokenizer = load(str(community.model_path(name)))
        elif name == "Original":
            model, tokenizer = load(BASE)
        else:
            model, tokenizer = load(BASE, adapter_path=str(ADAPTERS/name))
        _loaded = (name, model, tokenizer)
    return _loaded[1:]
app = FastAPI(title="Aporia Journey Laboratory")

MODES = ("creature", "mystery", "collection")
STAGES = {
    "creature": ["Appearance", "Trace or behaviour", "Habitat or belonging", "Identity or unusual ability", "Bestiary entry"],
    "mystery": ["Evidence of an unexplained event", "Possible witness", "Connection or contradiction", "Possible resolution", "Resolved mystery"],
    "collection": ["First object", "Associated object", "Contrasting object", "Final object", "Inventory of curiosities"],
}
PREMISE_TRIGGERS = {
    "creature": "Yesterday, a strange creature was sighted in these streets:",
    "mystery": "You find a handwritten letter on a bench with a mystery to be solved. It reads:",
    "collection": "The collector had spent his entire life searching for things that",
}
TRIGGERS = {
    "creature": ["Traces of an unknown creature. Riddle:", "What the creature leaves behind. Riddle:", "Where the creature belongs. Riddle:", "Its unknown nature. Riddle:", "Bestiary. Name, nature, habitat and traces:"],
    "mystery": ["The first evidence of this mystery. Riddle:", "A witness to the mystery. Riddle:", "An unexpected connection. Riddle:", "The last clue. Riddle:", "The mystery and its possible resolution:"],
    "collection": ["The first object in this collection. Riddle:", "A curious association. Next object:", "An object that contradicts the others:", "The missing object. Riddle:", "Cabinet of curiosities. Title and inventory:"],
}

def models():
    return ["Original", ALTERNATIVE] + [n for n in community.MODELS if community.ready(n)] + sorted(p.name for p in ADAPTERS.glob("*") if p.is_dir() and (p/"adapters.safetensors").is_file() and (p/"adapter_config.json").is_file())

def get_run(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise ValueError("Invalid run ID.")
    return ARCHIVE / value

def clean(value, maxlen=8000):
    if not isinstance(value, str) or len(value) > maxlen:
        raise ValueError("Invalid or overly long text.")
    return value.strip()

def make_prompt(mode, stage, geography, initial, history, trigger, memory, premise=""):
    parts = ["Geography: " + geography]
    if initial:
        parts.append("Initial photograph: " + initial)
    if stage >= 0:
        parts.append("Initial premise:\n" + premise)
    if memory == "evidence":
        for i, item in enumerate(history):
            parts.append(f"Discovery {i+1} ({STAGES[mode][i]}): {clean(item.get('evidence') or item['response'])}")
    else:
        chosen = history if memory == "full" else history[-1:] if memory == "last" else []
        for i, item in enumerate(chosen, start=len(history)-len(chosen)):
            parts.append(f"{STAGES[mode][i]}:\n{clean(item['generated'])}\nPhotographic interpretation: {clean(item['response'])}")
    if stage == 4:
        parts.append("Collected photographic responses:\n" + "\n".join(f"{i+1}. {clean(item['response'])}" for i,item in enumerate(history)))
    parts.append(trigger)
    return "\n\n".join(parts)

def validate(d):
    mode = d["mode"]
    if mode not in MODES: raise ValueError("Unknown mode.")
    stage = int(d["stage"])
    if not -1 <= stage <= 4: raise ValueError("Unknown encounter.")
    history = d.get("history", [])
    if not isinstance(history,list) or len(history) != max(0, stage): raise ValueError("Complete the previous encounters first.")
    for item in history:
        if not clean(item["generated"]) or not clean(item["response"]): raise ValueError("Previous encounter is unfinished.")
    geo = clean(d["geography"], 4000)
    trigger = clean(d["trigger"], 2000)
    initial = clean(d.get("initial", ""),4000)
    memory = d.get("memory","full")
    if not geo or not trigger or memory not in ("full","last","none","evidence"): raise ValueError("Enter geography and a linguistic trigger.")
    premise = clean(d.get("premise", ""), 12000)
    if stage >= 0 and not premise: raise ValueError("Accept a premise before beginning the journey.")
    if stage == -1 and premise: raise ValueError("Premise generation must start without a previous premise.")
    # Final always includes all four photographic responses, regardless of memory.
    prompt = make_prompt(mode,stage,geo,initial,history,trigger,memory,premise)
    return prompt

def instruct_prompt(d, prompt):
    stage=int(d["stage"])
    if stage==-1:
        goal="Write a short fictional opening premise that establishes one concrete unresolved curiosity and why the traveller should investigate."
    elif stage==4:
        goal="Produce the final creative artefact: "+STAGES[d["mode"]][4]+". Synthesize the actual discoveries into something new; do not simply repeat an encounter."
    else:
        goal="Write one short, playful and unusual investigative clue for this stage: "+STAGES[d["mode"]][stage]+". Let the traveller interpret a visible object or relationship; do not reveal an answer."
    return goal+" Distinguish fiction from real geography: never invent factual directions or require unsafe or private access. Use supplied geography as inspiration. Return only the finished text, not an explanation. The linguistic trigger below is inspiration.\n\n"+prompt

def mediation_active(d):
    return d.get("mediation_enabled") is True and 1 <= int(d["stage"]) <= 3

def mediation_prompt(d):
    """Use accepted exchanges, not rejected attempts, to build a compact memory."""
    stage=int(d["stage"]); mode=d["mode"]
    parts=[
        "Extract a small narrative memory for a fictional urban exploration game. "
        "Return 2–4 short evocative fragments, ideally under 45 words total, separated by semicolons. "
        "Retain a distinctive element of the opening curiosity, a detail from the latest discovery, "
        "and a possible relationship relevant to the next stage. Earlier discoveries may inform the relationship. "
        "Keep imaginative possibilities open, not resolved. Do not write a riddle, answer, instructions, or directions. "
        "Do not invent observed facts, landmarks or photographic details; keep imagined associations distinct from evidence.",
        "Journey: "+mode+" | Next stage: "+STAGES[mode][stage],
        "Initial premise: "+clean(d["premise"],12000),
        "Current territory: "+clean(d["geography"],4000),
    ]
    if d.get("initial"): parts.append("Initial photo: "+clean(d["initial"],4000))
    for i,item in enumerate(d["history"]):
        parts.append(f"Encounter {i+1} ({STAGES[mode][i]}): {clean(item['generated'])}\n"
                     f"Photographic description: {clean(item['response'])}\n"
                     f"Selected discovery: {clean(item.get('evidence') or item['response'])}")
    return "\n\n".join(parts)

def mediated_prompt(d, fragments):
    # The actual geography and trigger remain independent, unmodified inputs.
    return "\n\n".join(["Geography: "+clean(d["geography"],4000),
                         "Narrative fragments: "+clean(fragments,2000),
                         clean(d["trigger"],2000)])

def mediation_settings(d):
    name=d.get("mediator_model")
    if not is_chat(name) or name not in models(): raise ValueError("Choose an available chat model for narrative mediation.")
    if d.get("model") not in models() or is_chat(d.get("model")) or d.get("model") in ("Original",None):
        raise ValueError("Choose one of your trained adapters for mediated encounters.")
    return name

def model_revision(name):
    return json.loads((community.model_path(name)/"aporia-source.json").read_text()).get("revision") if name in community.MODELS else None

def run_mediation(d, run, seed, mx, stream_generate, make_sampler):
    name=mediation_settings(d)
    content=mediation_prompt(d)
    t=time.perf_counter()
    model,tokenizer=get_model(name)
    prompt=tokenizer.apply_chat_template([{"role":"user","content":content}],tokenize=False,add_generation_prompt=True)
    load_seconds=round(time.perf_counter()-t,2)
    # Independent random seed; the riddle generator is reset to its own seed below.
    mx.random.seed(seed)
    t=time.perf_counter()
    raw=""; count=0
    stream=stream_generate(model,tokenizer,prompt=prompt,max_tokens=120,sampler=make_sampler(temp=.6),logits_processors=[])
    try:
        for response in stream:
            raw+=response.text; count=response.generation_tokens
    finally: stream.close()
    seconds=round(time.perf_counter()-t,2)
    fragments=raw.strip()
    # Avoid passing a visibly clipped or empty memory to the riddle model.
    if count>=120 or not any(c.isalpha() for c in fragments) or len(fragments)>2000:
        fragments=""
    record={"stage":d["stage"],"model":name,"base":source_model(name),"model_revision":model_revision(name),
            "prompt":prompt,"content_prompt":content,"raw_generated":raw,"fragments":fragments,
            "seed":seed,"temperature":.6,"tokens":120,"generated_tokens":count,
            "generation_seconds":seconds,"load_seconds":load_seconds}
    write_json(run/("mediation-"+uuid4().hex+".json"),record)
    if not fragments: raise ValueError("Mediator produced empty or truncated fragments. Try a new seed or disable mediation; its raw output is archived.")
    return record

def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(path)

@app.get("/")
def index():
    return FileResponse(HERE/"index.html")

@app.get("/api/config")
def config():
    return {"models":models(),"community_models":{n:{"installed":community.ready(n),"source":community.source(n)} for n in community.MODELS},"stages":STAGES,"triggers":TRIGGERS,"premise_triggers":PREMISE_TRIGGERS,"photo_available":PHOTO_PYTHON.is_file() and PHOTO_WORKER.is_file()}

@app.post("/api/new")
def new():
    run = uuid4().hex
    get_run(run).mkdir(parents=True)
    return {"run":run}

@app.post("/api/preview")
def preview(d:dict=Body(...)):
    try:
        prompt=validate(d)
        if mediation_active(d):
            mediation_settings(d)
            return {"prompt":mediated_prompt(d,"[Generated fragments will appear here after mediation.]"),"chat":False,"mediation_prompt":mediation_prompt(d)}
        return {"prompt":instruct_prompt(d,prompt) if is_chat(d.get("model")) else prompt,"chat":is_chat(d.get("model"))}
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))

@app.post("/api/generate")
def generate(d:dict=Body(...)):
    try:
        run=get_run(d["run"])
        if not run.is_dir(): raise ValueError("Start a new comparison.")
        prompt=validate(d)
        name=d["model"]
        if name not in models(): raise ValueError("Unknown model.")
        seed=int(d.get("seed",42)); temp=float(d.get("temperature",.9)); limit=int(d.get("tokens",120)); extra=int(d.get("closure",100)); penalty=float(d.get("penalty",1))
        if not (0<=seed<2**32 and 0<=temp<=2 and 1<=limit<=500 and 0<=extra<=200 and 1<=penalty<=1.5): raise ValueError("Invalid generation settings.")
        with LOCK:
            import mlx.core as mx
            from mlx_lm import stream_generate
            from mlx_lm.sample_utils import make_sampler
            total_start=time.perf_counter()
            mediation=None
            if mediation_active(d):
                mediation=run_mediation(d,run,seed,mx,stream_generate,make_sampler)
                prompt=mediated_prompt(d,mediation["fragments"])
            t=time.perf_counter()
            model,tokenizer=get_model(name)
            content_prompt=prompt
            if is_chat(name):
                prompt=tokenizer.apply_chat_template([{"role":"user","content":instruct_prompt(d,content_prompt)}],tokenize=False,add_generation_prompt=True)
            load_seconds=round(time.perf_counter()-t,2)
            processors=[]
            if penalty>1:
                from mlx_lm.sample_utils import make_logits_processors
                processors=make_logits_processors(repetition_penalty=penalty,repetition_context_size=64)
            mx.random.seed(seed)
            def produce(p, n, close=False):
                out=""; count=0
                stream=stream_generate(model,tokenizer,prompt=p,max_tokens=n,sampler=make_sampler(temp=temp),logits_processors=processors)
                try:
                    for part in stream:
                        out+=part.text; count=part.generation_tokens
                        if close and ENDING.search(out): break
                finally: stream.close()
                return out,count
            t=time.perf_counter()
            raw,count=produce(prompt,limit)
            output=raw.strip(); closure="natural"
            if output and not complete(output) and extra and not is_chat(name):
                more,n=produce(prompt+raw,extra,True)
                raw+=more; count+=n; output=raw.strip(); closure="continued"
            if not complete(output):
                matches=list(ENDING.finditer(output))
                output=output[:matches[-1].end()].strip() if matches else ""
                closure="trimmed" if output else "failed"
            if not any(c.isalpha() for c in output): output=""; closure="failed"
            record={"mode":d["mode"],"stage":d["stage"],"prompt":prompt,"generated":output,"raw_generated":raw,"closure":closure,"generated_tokens":count,"generation_seconds":round(time.perf_counter()-t,2),"load_seconds":load_seconds,"model":name,"base":source_model(name),"content_prompt":content_prompt,"seed":seed,"temperature":temp,"tokens":limit,"closure_allowance":extra,"penalty":penalty,"memory":d.get("memory","full"),"geography":d["geography"],"initial":d.get("initial",""),"history":d.get("history",[]),"trigger":d["trigger"],"premise":d.get("premise",""),"prompt_format":"chat" if is_chat(name) else "completion","model_revision":json.loads((community.model_path(name)/"aporia-source.json").read_text()).get("revision") if name in community.MODELS else None,"base_seed":d.get("base_seed",seed),"attempt":d.get("attempt",0),"premise_attempt":d.get("premise_attempt",0),"complete_premise":(output if is_chat(name) else d["trigger"].strip()+" "+output) if d["stage"]==-1 and output else ""}
            record["mediation"]=mediation
            record["mediation_enabled"]=d.get("mediation_enabled") is True
            record["total_seconds"]=round(time.perf_counter()-total_start,2)
            write_json(run/("generation-"+uuid4().hex+".json"),record)
        return record
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Generation failed: {e}")

@app.post("/api/photo")
def photo(d:dict=Body(...)):
    try:
        run=get_run(d["run"])
        if not run.is_dir(): raise ValueError("Start a comparison first.")
        image=d["image"]
        if not isinstance(image,str) or len(image)>21_000_000: raise ValueError("Choose an image under 15 MB.")
        header,data=image.split(",",1)
        if not header.startswith("data:image/") or not header.endswith(";base64"): raise ValueError("Choose an image.")
        raw=base64.b64decode(data,validate=True)
        if not raw or len(raw)>15_000_000: raise ValueError("Choose an image under 15 MB.")
        if not PHOTO_PYTHON.is_file() or not PHOTO_WORKER.is_file(): raise ValueError("V4 photographic worker or its Python environment is missing. Enter a manual caption instead.")
        folder=run/"photos"/uuid4().hex; folder.mkdir(parents=True)
        original=folder/"original.bin"; original.write_bytes(raw)
        output=folder/"translation.json"
        with LOCK:
            result=subprocess.run([str(PHOTO_PYTHON),str(PHOTO_WORKER),"--original",str(original),"--processed",str(folder/"photo.jpg"),"--result",str(output)],capture_output=True,text=True,timeout=300)
        if result.returncode: raise RuntimeError((result.stderr or result.stdout)[-2000:])
        record=json.loads(output.read_text())
        record["photo_id"]=folder.name
        return record
    except (ValueError,KeyError,TypeError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Photo translation failed: {e}")

@app.post("/api/save")
def save(d:dict=Body(...)):
    try:
        run=get_run(d["run"])
        if not run.is_dir(): raise ValueError("Start a new comparison.")
        if len(json.dumps(d,ensure_ascii=False))>2_000_000: raise ValueError("Archive too large.")
        with LOCK: write_json(run/"comparison.json",d)
        return {"saved":True,"path":str(run/"comparison.json")}
    except (ValueError,KeyError,TypeError) as e: raise HTTPException(400,str(e))

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8008)
