"""Hybrid companion interpretation, using the journey server's model loader."""
import re, json

COMPANIONS={
    "Twins":"Look for duality, contrast, pairs, resemblance and unexpected associations. Speak as two curious companions with a shared voice.",
    "Storyteller":"Notice traces, objects, inscriptions and possible connections to the unfolding fictional story. Speak as a curious teller of tales.",
    "Bird":"Notice perspectives, shapes, positions, relationships and overlooked details. Speak as an observant, playful bird."
}
def clean(x,limit=12000):
    if not isinstance(x,str) or len(x)>limit: raise ValueError("Invalid or overly long text.")
    return x.strip()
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
GOALS={"Appearance":"the creature's appearance","Trace or behaviour":"a trace of the creature","Habitat or belonging":"the creature's habitat","Identity or unusual ability":"the creature's unusual ability","Evidence":"evidence of the mystery","Witness":"a possible witness or trace of the mystery","Connection":"a connection between discoveries","Resolution":"a possible explanation","First object":"an object for the collection","Associated object":"an association with the collection","Contrasting object":"a contrast within the collection","Final object":"the missing piece of the collection"}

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

def riddle_fragments(riddle):
    # Number exact text spans supplied by Python; the model selects indices
    # rather than inventing quotations. Preserve the actual riddle words.
    pieces=[x.strip() for x in re.split(r"(?<=[.!?;])\s+|\n+",riddle) if x.strip()]
    return pieces or [riddle]

# Deliberately modest synonym list, not a semantic classifier.
ALIASES = {
    "elevated": {"high", "raised", "lifted", "up high"},
    "dark": {"shaded", "shadowy", "dim"},
    "light": {"bright", "illuminated"},
    "repeated": {"repetitive", "recurring", "duplicated"},
    "still": {"stationary", "motionless", "immobile"},
    "moving": {"in motion"},
    "rough": {"coarse"},
    "smooth": {"even textured"},
    "shiny": {"glossy", "lustrous"},
    "broken": {"fractured", "shattered"},
    "round": {"circular"},
    "angular": {"pointed", "sharp angled"},
    "old": {"aged"},
    "new": {"recent"},
    "large": {"big"},
    "small": {"tiny"},
    "hidden": {"concealed", "unseen"},
    "visible": {"in sight"},
    "human like": {"person like"},
    "animal like": {"beast like"},
}
def canonical_feature(value):
    norm=re.sub(r"[-\s]+"," ",value.casefold()).strip()
    norm=re.sub(r"^(?:(?:appears?|seems?|looks?|is|are|being|visibly|very|rather|quite|slightly|somewhat)\s+)+","",norm)
    for name,aliases in ALIASES.items():
        if norm in aliases: return name
    return norm

def extraction_prompt(d):
    riddle,goal,features,rules=inspect_input(d)
    f="\n".join(f"{i}: {x}" for i,x in enumerate(features))
    r="\n".join(f"{i}: {x[0]} — {x[1]}" for i,x in enumerate(rules))
    return ("Select exactly ONE fixed observable characteristic by its index, and invent ONE additional "
            "observable adjective or short adjective phrase grounded in the original riddle. The new phrase "
            "must not duplicate or paraphrase any item in the fixed vocabulary. It must describe something safely visible now. It must fit grammatically after 'something' "
            "or 'appears'. Avoid named objects, "
            "places, people, unavailable events, unsafe actions, or claims that something actually exists. "
            "Choose ONE numbered operation compatible with both characteristics and the investigation goal. "
            "Choose a numbered fragment FROM THE RIDDLE for each characteristic. Never choose words from the premise or geography as riddle evidence. If the riddle contains counts, repeated forms or spatial relationships, consider how those can become an observable search task. The two characteristics must be meaningfully different. "
            "Use geography and earlier discoveries only to help select feasible clues, not as evidence for invented facts. "
            "Return only a JSON object with six fields: fixed (integer vocabulary index), interpreted (new observable phrase), rule (integer operation index), fixed_fragment (integer riddle fragment index), interpreted_fragment (integer riddle fragment index), reverse (boolean). "
            "reverse=true places the interpreted characteristic first in the rule; false places the fixed characteristic first."
            f"\n\nCompanion: {d['companion']}\nCharacter: {clean(d.get('personality',''),3000)}"
            f"\nInvestigation goal: {goal}\nRiddle: {riddle}\nGeography: {clean(d.get('geography',''),4000)}"
            f"\nFictional premise: {clean(d.get('premise',''),4000)}"
            f"\nEarlier discoveries: {clean(d.get('memory',''),4000)}"
            f"\n\nRiddle fragments (indices):\n"+ "\n".join(f"{i}: {piece}" for i,piece in enumerate(riddle_fragments(riddle)))+f"\n\nFixed vocabulary (indices):\n{f}\n\nOperations (indices):\n{r}")

def selection(d, obj, strict=True):
    riddle,goal,features,rules=inspect_input(d)
    if not isinstance(obj,dict): raise ValueError("Selection must be an object.")
    a,k=obj.get("fixed"),obj.get("rule")
    if type(a) is not int or type(k) is not int or not(0<=a<len(features) and 0<=k<len(rules)):
        raise ValueError("Select one fixed characteristic and a valid operation.")
    new=clean(obj.get("interpreted",""),60)
    if not re.fullmatch(r"[\w][\w '’\-]*",new) or len(new.split())>7:
        raise ValueError("Enter one new observable adjective phrase (1–7 words, letters, numbers, spaces, apostrophes or hyphens).")
    if canonical_feature(new) in {canonical_feature(x) for x in features}:
        raise ValueError("The interpreted characteristic repeats or closely paraphrases the fixed vocabulary. Choose a different observable property.")
    if re.match(r"^(?:appears?|seems?|looks?|is|are|being)\s+",new,re.I):
        raise ValueError("Use only an adjective phrase, not a verb such as appears or seems.")
    pieces=riddle_fragments(riddle)
    fi,ii=obj.get("fixed_fragment"),obj.get("interpreted_fragment")
    if type(fi) is not int or type(ii) is not int or not(0<=fi<len(pieces) and 0<=ii<len(pieces)):
        raise ValueError("Use valid numbered riddle fragment indices for both characteristics.")
    fe,ie=pieces[fi],pieces[ii]
    reverse=obj.get("reverse",False)
    if type(reverse) is not bool: raise ValueError("Reverse must be true or false.")
    first,second=(new,features[a]) if reverse else (features[a],new)
    hint=rules[k][1].format(a=first,b=second,goal=goal)
    return {"fixed":a,"interpreted":new,"rule":k,"fixed_evidence":fe,
            "interpreted_evidence":ie,"fixed_fragment":fi,"interpreted_fragment":ii,"reverse":reverse,"feature_fixed":features[a],
            "feature_interpreted":new,"feature_a":first,"feature_b":second,
            "operation":rules[k][0],"hint":hint,"evidence_exact":all(bool(q) and q in riddle for q in (fe,ie))}

def parse_selection(raw):
    # Accept plain JSON or a single fenced JSON result, never executable code.
    s=raw.strip()
    if s.startswith("```"):
        s=re.sub(r"^```(?:json)?\s*","",s,flags=re.I)
        s=re.sub(r"\s*```$","",s)
    return json.loads(s)

