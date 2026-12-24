"""Private, local Aporia journey comparison laboratory."""
import base64
import gc
import community
import companion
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
app = FastAPI(title="Aporia Integrated Walk")

MODES = ("creature", "mystery", "collection")
STAGES = {
    "creature": ["Appearance", "Trace or behaviour", "Habitat or belonging", "Identity or unusual ability", "Bestiary entry"],
    "mystery": ["Evidence of an unexplained event", "Possible witness", "Connection or contradiction", "Possible resolution", "Resolved mystery"],
    "collection": ["First object", "Associated object", "Contrasting object", "Final object", "Inventory of curiosities"],
}
PREMISE_TRIGGERS = {
    "creature": "Yesterday, a strange creature was sighted in these streets:",
    "mystery": "A peculiar, harmless and impossible event has occurred in this neighbourhood. A fictional note describes what happened and what remains unexplained:",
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
        parts.append("Collected photographic responses:\n" + "\n".join(f"{i+1}. {clean(item['response'])}" + (f" | Traveller interpretation: {clean(item['evidence'])}" if item.get("evidence") else "") for i,item in enumerate(history)))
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
        if d["mode"]=="mystery": goal+=" Use two or three short, simple sentences, ideally 35–60 words. Establish one playful, non-criminal fictional event and one clear unresolved question. State what might be investigated. Do not invent a named person, place, street, or facts about the real city. Do not solve it or narrate the traveller taking action."
    elif stage==4:
        goal="Produce the final creative artefact: "+STAGES[d["mode"]][4]+". Synthesize the actual discoveries into something new; do not simply repeat an encounter."
        if d["mode"]=="mystery": goal+=" Offer a fictional interpretation of the original event, explicitly linking the four discoveries. Do not claim real facts have been proven."
    else:
        goal="Write one short, playful and unusual investigative clue for this stage: "+STAGES[d["mode"]][stage]+". Let the traveller interpret a visible object or relationship; do not reveal an answer."
    return goal+" Distinguish fiction from real geography: never invent factual directions or require unsafe or private access. Use supplied geography as inspiration. Return only the finished text, not an explanation. The linguistic trigger below is inspiration.\n\n"+prompt

def mediation_active(d):
    return d.get("mediation_enabled") is True and (0 if d.get("mode")=="mystery" else 1) <= int(d["stage"]) <= 3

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
    if mode=="mystery":
        parts[0]=("Read the accepted fictional mystery and the actual discoveries. Return only a JSON object with four string fields: event (one concise sentence describing the fictional event), question (what remains unexplained), focus (a short noun phrase for the current investigation, grammatical after 'a clue to'; specific to the mystery and observable in a public place), fragments (2–4 brief evocative phrases separated by semicolons for a creative riddle generator). The focus must not name a particular object or location that must exist. Keep the original incident consistent. For the first encounter no discoveries exist yet; use the opening and territory. Treat geographic information separately from fictional facts. Never invent observed evidence, street names or directions. Do not generate a riddle or solve the mystery.")
    if d.get("initial"): parts.append("Initial photo: "+clean(d["initial"],4000))
    for i,item in enumerate(d["history"]):
        if mode=="mystery" and item.get("mystery_state"):
            parts.append("Previous accepted narrative state: "+clean(json.dumps(item["mystery_state"],ensure_ascii=False),1000))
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

def parse_mystery_state(raw):
    obj=companion.parse_selection(raw)
    if not isinstance(obj,dict): raise ValueError("Mystery state must be a JSON object.")
    state={key:clean(obj.get(key,""),limit) for key,limit in (("event",300),("question",250),("focus",160),("fragments",600))}
    if not all(state.values()): raise ValueError("Mystery state requires event, question, focus and fragments.")
    return state

def run_mediation(d, run, seed, mx, stream_generate, make_sampler):
    name=mediation_settings(d)
    content=mediation_prompt(d)
    t=time.perf_counter()
    model,tokenizer=get_model(name)
    prompt=tokenizer.apply_chat_template([{"role":"user","content":content}],tokenize=False,add_generation_prompt=True)
    load_seconds=round(time.perf_counter()-t,2)
    # Independent random seed; the riddle generator is reset to its own seed below.
    structured=d["mode"]=="mystery"
    limit=200 if structured else 120
    attempts=[]
    state=None
    for i in range(2 if structured else 1):
        content_try=content+(("\nCorrect the previous invalid format: "+attempts[-1]["error"]) if i else "")
        prompt=tokenizer.apply_chat_template([{"role":"user","content":content_try}],tokenize=False,add_generation_prompt=True)
        mx.random.seed((seed+i)%2**32)
        t=time.perf_counter()
        raw=""; count=0
        stream=stream_generate(model,tokenizer,prompt=prompt,max_tokens=limit,sampler=make_sampler(temp=.6),logits_processors=[])
        try:
            for response in stream:
                raw+=response.text; count=response.generation_tokens
        finally: stream.close()
        seconds=round(time.perf_counter()-t,2)
        fragments=raw.strip()
        record={"stage":d["stage"],"model":name,"base":source_model(name),"model_revision":model_revision(name),
                "prompt":prompt,"content_prompt":content_try,"raw_generated":raw,"fragments":"",
                "seed":(seed+i)%2**32,"temperature":.6,"tokens":limit,"generated_tokens":count,
                "generation_seconds":seconds,"load_seconds":load_seconds}
        try:
            if count>=limit or not any(c.isalpha() for c in fragments) or len(fragments)>2000:
                raise ValueError("Mediator produced empty or truncated fragments.")
            if structured:
                state=parse_mystery_state(raw)
                fragments=state["fragments"]+"; "+state["focus"]
                record["mystery_state"]=state
            record["fragments"]=fragments
        except (ValueError,TypeError,KeyError) as e:
            record["error"]=str(e)
        attempts.append(record.copy())
        write_json(run/("mediation-"+uuid4().hex+".json"),record)
        if record["fragments"]:
            record["attempts"]=attempts
            return record
    raise ValueError("Mediator produced no valid memory. Try a new seed or disable mediation; raw attempts are archived.")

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
    return {"models":models(),"community_models":{n:{"installed":community.ready(n),"source":community.source(n)} for n in community.MODELS},"stages":STAGES,"triggers":TRIGGERS,"premise_triggers":PREMISE_TRIGGERS,"companions":companion.COMPANIONS,"photo_available":PHOTO_PYTHON.is_file() and PHOTO_WORKER.is_file()}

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
            record["id"]=uuid4().hex
            record["mediation"]=mediation
            record["mediation_enabled"]=d.get("mediation_enabled") is True
            record["total_seconds"]=round(time.perf_counter()-total_start,2)
            write_json(run/("generation-"+record["id"]+".json"),record)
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


# Companion requests are tied to the exact archived riddle, so regenerating
# cannot silently reuse the interpretation of a different text.
HINT_GOALS={
    "creature":["Appearance","Trace or behaviour","Habitat or belonging","Identity or unusual ability"],
    "mystery":["Evidence","Witness","Connection","Resolution"],
    "collection":["First object","Associated object","Contrasting object","Final object"],
}

def companion_generate(name, content, seed, temperature, limit):
    import mlx.core as mx
    from mlx_lm import stream_generate
    from mlx_lm.sample_utils import make_sampler, make_logits_processors
    t=time.perf_counter()
    model,tokenizer=get_model(name)
    prompt=tokenizer.apply_chat_template([{"role":"user","content":content}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    load_seconds=round(time.perf_counter()-t,2)
    mx.random.seed(seed)
    t=time.perf_counter()
    raw=""; count=0
    stream=stream_generate(model,tokenizer,prompt=prompt,max_tokens=limit,sampler=make_sampler(temp=temperature),logits_processors=make_logits_processors(repetition_penalty=1.1,repetition_context_size=64))
    try:
        for response in stream:
            raw+=response.text
            count=response.generation_tokens
    finally:
        stream.close()
    return {"model":name,"source":source_model(name),"revision":model_revision(name),"content_prompt":content,"prompt":prompt,"raw_generated":raw,"seed":seed,"temperature":temperature,"max_tokens":limit,"generated_tokens":count,"penalty":1.1,"load_seconds":load_seconds,"generation_seconds":round(time.perf_counter()-t,2)}

def build_hint(run, generation, name, character, voice, seed, personality=""):
    goal=companion.GOALS[HINT_GOALS[generation["mode"]][generation["stage"]]]
    state=(generation.get("mediation") or {}).get("mystery_state")
    if state: goal=state["focus"]
    data={"riddle":generation["generated"],"goal":goal,"companion":character,
          "personality":personality or companion.COMPANIONS[character],
          "features":companion.FEATURES,"rules":[list(r) for r in companion.RULES[character]],
          "geography":generation["geography"],"premise":generation["premise"][:4000],"mystery_state":state,
          "memory":"\n".join(f"{i+1}. {h.get('evidence') or h['response']}" for i,h in enumerate(generation["history"]))[:4000]}
    record={"id":uuid4().hex,"generation_id":generation["id"],"stage":generation["stage"],
            "input":data,"companion":character,"model":name,"selected":None,"extraction_attempts":[],
            "expression_attempts":[],"hint":"","rule_hint":"","status":"extraction_failed","warnings":[]}
    path=run/("hint-"+record["id"]+".json")
    # Keep unsuccessful attempts even when an inference raises.
    try:
        prompt=companion.extraction_prompt(data)
        for i in range(2):
            r=companion_generate(name,prompt+(("\nCorrect the previous invalid selection: "+record["extraction_attempts"][-1]["error"]) if i else ""), (seed+i)%2**32,.4,200)
            record["extraction_attempts"].append(r)
            try:
                selected=companion.selection(data,companion.parse_selection(r["raw_generated"]),strict=True)
            except (ValueError,TypeError,KeyError) as e:
                r["error"]=str(e);continue
            record["selected"]=selected
            break
        if not record["selected"]:
            return record
        selected=record["selected"]
        record["rule_hint"]=record["hint"]=selected["hint"]
        record["status"]="rule"
        if voice:
            # Voice is an optional phrasing, never the sole source of rules.
            prompt=("You are The "+character+". "+data["personality"]+"\n"
                    "Restate the following instruction in a friendly, curious character voice. Preserve both exact characteristic phrases and the investigative operation and goal. "
                    "One complete sentence, no new objects, people, locations, actions or facts. End with punctuation. Return only the hint.\n"+selected["hint"])
            for i in range(2):
                r=companion_generate(name,prompt,(seed+2+i)%2**32,.6,100)
                record["expression_attempts"].append(r)
                out=r["raw_generated"].strip()
                if complete(out) and all(f.casefold() in out.casefold() for f in (selected["feature_fixed"],selected["feature_interpreted"])):
                    record["hint"]=out;record["status"]="expressed";break
                r["error"]="Incomplete sentence or missing exact characteristic phrase."
            if record["status"]=="rule":
                record["warnings"].append("Character phrasing did not pass the completion/characteristic checks. The constructed rule is shown instead.")
        return record
    except Exception as e:
        record["warnings"].append("Model error: "+str(e))
        return record
    finally:
        write_json(path,record)

@app.post("/api/companion")
def companion_hint(d:dict=Body(...)):
    try:
        run=get_run(d["run"])
        if not run.is_dir(): raise ValueError("Start a journey first.")
        gid=d["generation_id"]
        if not isinstance(gid,str) or not re.fullmatch(r"[a-f0-9]{32}",gid): raise ValueError("Choose a generated riddle first.")
        source=run/("generation-"+gid+".json")
        if not source.is_file(): raise ValueError("This riddle is not in the current journey.")
        generation=json.loads(source.read_text())
        if not 0<=generation["stage"]<=3 or not generation["generated"]: raise ValueError("Hints are available for encounters only.")
        name=d["model"];character=d["companion"]
        if name not in community.MODELS or not community.ready(name): raise ValueError("Choose an installed companion model.")
        if character not in companion.COMPANIONS: raise ValueError("Choose a companion.")
        seed=int(d.get("seed",generation["seed"]))
        if not 0<=seed<2**32: raise ValueError("Invalid seed.")
        personality=clean(d.get("personality",""),3000)
        with LOCK:
            return build_hint(run,generation,name,character,d.get("voice") is True,seed,personality)
    except (ValueError,KeyError,TypeError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Companion failed: {e}")


if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8013)
