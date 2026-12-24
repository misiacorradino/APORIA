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
app=FastAPI(title="Aporia Companion Hybrid Laboratory")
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

# Editable experimental defaults, not final character lore.
RULES={
 "Twins":[
  ("Duality","Look for something that appears both {a} and {b}; let it suggest {goal}."),
  ("Contrast","Find something {a} beside something {b} that could suggest {goal}."),
  ("Resemblance","Look for a resemblance to a face in something {a} or {b}, as a clue to {goal}.")],
 "Storyteller":[
  ("Trace","Look for something {a} that seems to have become {b}, as a clue to {goal}."),
  ("Association","Find a possible connection between something {a} and something {b}; let it suggest {goal}."),
  ("Imagined story","Look for something {a} that might once have been {b}; what could it tell you about {goal}?")],
 "Bird":[
  ("Perspective","Look for something that appears {a} from one safe viewpoint and {b} from another, as a clue to {goal}."),
  ("Position","Observe something {a} in relation to something {b}; consider {goal}."),
  ("Overlooked detail","Look for a small detail that seems {a} within something {b}, as a clue to {goal}.")]
}
FEATURES=["buried","elevated","light","dark","rough","smooth","still","moving","old","new","natural","artificial","solid","transparent","round","angular","large","small","hidden","visible","empty","full","dusty","shiny","human-like","animal-like","broken","whole","low","high","repeated","singular"]
GOALS={"Appearance":"the creature's appearance","Trace or behaviour":"a trace of the creature","Habitat or belonging":"the creature's habitat","Identity or unusual ability":"the creature's unusual ability","Evidence":"evidence of the mystery","Witness":"a possible witness to the mystery","Connection":"a connection between discoveries","Resolution":"a possible explanation","First object":"an object for the collection","Associated object":"an association with the collection","Contrasting object":"a contrast within the collection","Final object":"the missing piece of the collection"}

def inspect_input(d):
    riddle=clean(d["riddle"],4000)
    goal=clean(d["goal"],200)
    if not riddle or not goal: raise ValueError("Enter the riddle and investigation goal.")
    features=d["features"]
    if not isinstance(features,list) or not 2<=len(features)<=60: raise ValueError("Provide 2–60 features.")
    features=[clean(x,50) for x in features]
    if any(not x or not re.fullmatch(r"[a-zA-Z][a-zA-Z -]*",x) for x in features) or len(set(features))!=len(features):
        raise ValueError("Features must be unique words or short adjective phrases, using letters, spaces or hyphens.")
    rules=d["rules"]
    if d["companion"] not in RULES or not isinstance(rules,list) or not 1<=len(rules)<=10: raise ValueError("Choose a companion and 1–10 rules.")
    for rule in rules:
        if not isinstance(rule,list) or len(rule)!=2: raise ValueError("Each rule needs a name and a template.")
        clean(rule[0],100)
        t=clean(rule[1],300)
        if not t or not all(k in t for k in ("{a}","{b}","{goal}")) or re.search(r"[{}]",re.sub(r"\{(?:a|b|goal)\}","",t)):
            raise ValueError("Each rule template needs {a}, {b} and {goal}; no other braces.")
    return riddle,goal,features,rules

def extraction_prompt(d):
    riddle,goal,features,rules=inspect_input(d)
    f="\n".join(f"{i}: {x}" for i,x in enumerate(features))
    r="\n".join(f"{i}: {x[0]} — {x[1]}" for i,x in enumerate(rules))
    return ("Select exactly ONE fixed observable characteristic by its index, and invent ONE additional "
            "observable adjective or short adjective phrase grounded in the original riddle. The new phrase "
           "must not duplicate any item in the fixed vocabulary. Derive the new characteristic exclusively from the current riddle. It must fit grammatically after 'something' "
           "or 'appears'. Avoid named objects, "
            "places, people, unavailable events, unsafe actions, or claims that something actually exists. "
            "The new characteristic must introduce a different quality, not repeat or elaborate the fixed characteristic. "
            "Both characteristics must be observable in an accessible urban environment. "
            "Choose ONE numbered operation compatible with both characteristics and the investigation goal. "
            "Quote exact words from the riddle for each characteristic, even if interpreting them metaphorically. "
            "Use geography and earlier discoveries only to help select feasible clues, not as evidence for invented facts. "
            "Return only JSON: "
            'Return a valid JSON object with six fields: fixed (integer index), interpreted (new adjective phrase), rule (integer index), fixed_evidence (string), interpreted_evidence (string), reverse (boolean). '
            "reverse=true places the interpreted characteristic first in the rule; false places the fixed characteristic first."
            f"\n\nCompanion: {d['companion']}\nCharacter: {clean(d.get('personality',''),3000)}"
            f"\nInvestigation goal: {goal}\nRiddle: {riddle}\nGeography: {clean(d.get('geography',''),4000)}"
            f"\nFictional premise: {clean(d.get('premise',''),4000)}"
            f"\nEarlier discoveries: {clean(d.get('memory',''),4000)}"
            f"\n\nFixed vocabulary (indices):\n{f}\n\nOperations (indices):\n{r}")

def selection(d, obj, strict=True):
    riddle,goal,features,rules=inspect_input(d)
    if not isinstance(obj,dict): raise ValueError("Selection must be an object.")
    a,k=obj.get("fixed"),obj.get("rule")
    if type(a) is not int or type(k) is not int or not(0<=a<len(features) and 0<=k<len(rules)):
        raise ValueError("Select one fixed characteristic and a valid operation.")
    new=clean(obj.get("interpreted",""),60)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 '’\-]*",new) or len(new.split())>7:
        raise ValueError("Enter one new observable adjective phrase (1–7 words, letters, spaces or hyphens).")
    norm=lambda x: re.sub(r"[-\s]+"," ",x.casefold()).strip()
    if norm(new) in {norm(x) for x in features}:
        raise ValueError("The interpreted characteristic duplicates the fixed vocabulary.")
    fe=clean(obj.get("fixed_evidence",""),200)
    ie=clean(obj.get("interpreted_evidence",""),200)
   # Evidence is recorded but does not block generation.
    reverse=obj.get("reverse",False)
    if type(reverse) is not bool: raise ValueError("Reverse must be true or false.")
    first,second=(new,features[a]) if reverse else (features[a],new)
    hint=rules[k][1].format(a=first,b=second,goal=goal)
    return {"fixed":a,"interpreted":new,"rule":k,"fixed_evidence":fe,
            "interpreted_evidence":ie,"reverse":reverse,"feature_fixed":features[a],
            "feature_interpreted":new,"feature_a":first,"feature_b":second,
            "operation":rules[k][0],"hint":hint}

def parse_selection(raw):
    # Accept plain JSON or a single fenced JSON result, never executable code.
    s=raw.strip()
    if s.startswith("```"):
        s=re.sub(r"^```(?:json)?\s*","",s,flags=re.I)
        s=re.sub(r"\s*```$","",s)
    return json.loads(s)

def archive_step(d,step,record):
    record.update({"id":uuid4().hex,"step":step,"input":d})
    write(folder(d["run"])/(step+"-"+record["id"]+".json"),record)
    return record

@app.get("/api/rules")
def rules_config():
    return {"features":FEATURES,"rules":RULES,"goals":GOALS}

@app.post("/api/structured")
def structured(d:dict=Body(...)):
    try:
        folder(d["run"])
        prompt=extraction_prompt(d)
        with LOCK:
            record=run_hint(d,prompt)
            try: record["selection"]=selection(d,parse_selection(record["raw_generated"]))
            except (ValueError,TypeError,KeyError) as e:
                record["selection"]=None;record["validation_error"]=str(e)
            return archive_step(d,"extraction",record)
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Extraction failed: {e}")

@app.post("/api/rule")
def rule_hint(d:dict=Body(...)):
    try:
        result=selection(d,d["selection"],strict=False)
        with LOCK: return archive_step(d,"rule",{"model":"No model","selection":result,"hint":result["hint"],"generation_seconds":0})
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))

@app.post("/api/expression")
def expression(d:dict=Body(...)):
    try:
        folder(d["run"])
        selected=selection(d,d["selection"],strict=False)
        prompt=("You are The "+d["companion"]+". "+clean(d.get("personality",""),3000)+
                "\nExpress the following fixed investigative instruction in your own friendly, curious voice. "
                "Keep its investigation goal, two characteristics and operation unchanged. One clear sentence. "
                "Do not add objects, locations, actions, facts, explanations or a second riddle. Return the hint only.\n"+
                selected["hint"])
        with LOCK:
            record=run_hint(d,prompt)
            record["selection"]=selected
            return archive_step(d,"expression",record)
    except (ValueError,TypeError,KeyError) as e: raise HTTPException(400,str(e))
    except Exception as e: raise HTTPException(503,f"Expression failed: {e}")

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
    uvicorn.run(app,host="127.0.0.1",port=8011)
