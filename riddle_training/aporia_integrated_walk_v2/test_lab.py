"""Standard-library prompt tests; no Apple MLX model required."""
import tempfile
import json
import community
import sys
from types import SimpleNamespace, ModuleType
import unittest
from pathlib import Path
from unittest.mock import patch
import lab
from fastapi.testclient import TestClient

class LabTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(lab,"ARCHIVE",Path(self.temp.name))
        self.patch.start()
        self.client=TestClient(lab.app)
        self.run=self.client.post("/api/new").json()["run"]
    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()
    def test_rounds(self):
        for mode in lab.MODES:
            history=[]
            opening={"mode":mode,"stage":-1,"trigger":lab.PREMISE_TRIGGERS[mode],"geography":"Square. Brick walls.","initial":"A tree.","history":[]}
            r=self.client.post("/api/preview",json=opening)
            self.assertEqual(r.status_code,200)
            self.assertNotIn("Initial premise:",r.json()["prompt"])
            self.assertTrue(r.json()["prompt"].endswith(lab.PREMISE_TRIGGERS[mode]))
            for stage in range(5):
                d={"mode":mode,"stage":stage,"trigger":lab.TRIGGERS[mode][stage],"geography":"Square. Brick walls.","initial":"A tree.","history":history[:],"memory":"full","premise":"Accepted premise for "+mode}
                r=self.client.post("/api/preview",json=d)
                self.assertEqual(r.status_code,200)
                prompt=r.json()["prompt"]
                self.assertIn("Square. Brick walls.",prompt)
                self.assertIn("A tree.",prompt)
                self.assertIn("Accepted premise for "+mode,prompt)
                self.assertTrue(prompt.endswith(lab.TRIGGERS[mode][stage]))
                for i in range(stage):
                    self.assertIn(f"response {i}",prompt)
                history.append({"generated":f"Riddle {stage}?","response":f"response {stage}"})
    def test_memory(self):
        history=[{"generated":"A?","response":"first"},{"generated":"B?","response":"second"}]
        args={"mode":"creature","stage":2,"geography":"Park","initial":"","history":history,"trigger":"Riddle:","memory":"last","premise":"A shadow disappeared."}
        prompt=lab.validate(args)
        self.assertIn("second",prompt); self.assertNotIn("first",prompt)
        args["memory"]="none"
        self.assertNotIn("second",lab.validate(args))
        self.assertIn("A shadow disappeared.",lab.validate(args))
        args.update(stage=4,history=history*2)
        self.assertIn("first",lab.validate(args))
        self.assertIn("A shadow disappeared.",lab.validate(args))
    def test_generation_pipeline_with_stub(self):
        class Stream:
            def __iter__(self):
                return iter([SimpleNamespace(text="A curious creature?",generation_tokens=5)])
            def close(self): pass
        mx=ModuleType("mlx"); mx.core=SimpleNamespace(random=SimpleNamespace(seed=lambda _:None))
        lm=ModuleType("mlx_lm"); lm.stream_generate=lambda *a,**k:Stream()
        utils=ModuleType("mlx_lm.sample_utils"); utils.make_sampler=lambda **kw:None
        engine=SimpleNamespace(get_live_model=lambda name:(object(),object()))
        with patch.object(lab,"get_model",engine.get_live_model), patch.dict(sys.modules,{"mlx":mx,"mlx.core":mx.core,"mlx_lm":lm,"mlx_lm.sample_utils":utils}):
            result=self.client.post("/api/generate",json={"run":self.run,"mode":"creature","stage":-1,"geography":"Square","initial":"","history":[],"trigger":"Riddle:","model":"Original"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["generated"],"A curious creature?")
        self.assertEqual(result.json()["complete_premise"],"Riddle: A curious creature?")
        self.assertTrue(list((lab.ARCHIVE/self.run).glob("generation-*.json")))
    def test_progressive_and_ending(self):
        history=[{"generated":"A repeated clue?","response":"a brick","evidence":"red colour"},{"generated":"Another repeated clue?","response":"a sign","evidence":""}]
        args={"mode":"collection","stage":2,"geography":"Square","history":history,"trigger":"Next:","memory":"evidence","premise":"I collect things that speak."}
        prompt=lab.validate(args)
        self.assertIn("red colour",prompt)
        self.assertIn("a sign",prompt)
        self.assertNotIn("A repeated clue?",prompt)
        self.assertNotIn("a brick",prompt)
        args.update(stage=4,history=history*2)
        self.assertIn("a brick",lab.validate(args))
        self.assertTrue(lab.complete('Let us begin.”'))
    def test_instruct_preview(self):
        result=self.client.post("/api/preview",json={"mode":"mystery","stage":-1,"geography":"Square","trigger":"A letter:","history":[],"model":lab.ALTERNATIVE})
        self.assertTrue(result.json()["chat"])
        self.assertIn("unresolved curiosity",result.json()["prompt"])
    def test_community_models(self):
        with patch.object(community,"ROOT",Path(self.temp.name)/"models"):
            for name in community.MODELS:
                self.assertNotIn(name,lab.models())
                self.assertFalse(community.ready(name))
                target=community.model_path(name)
                target.mkdir(parents=True)
                (target/"config.json").write_text(json.dumps({"model_type":"qwen3","quantization":{"bits":4}}))
                (target/"model.safetensors").touch()
                (target/"tokenizer_config.json").write_text("{}")
                self.assertFalse(community.ready(name))
                (target/"aporia-source.json").write_text(json.dumps({"repo":community.source(name),"revision":"test"}))
                self.assertTrue(community.ready(name))
                self.assertIn(name,lab.models())
                result=self.client.post("/api/preview",json={"mode":"mystery","stage":-1,"geography":"Square","trigger":"A letter:","history":[],"model":name})
                self.assertTrue(result.json()["chat"])
                self.assertIn("unresolved curiosity",result.json()["prompt"])
            status=self.client.get("/api/config").json()["community_models"]
            self.assertTrue(all(v["installed"] for v in status.values()))
    def test_community_generation_with_stub(self):
        class Stream:
            def __iter__(self): return iter([SimpleNamespace(text="A strange letter.",generation_tokens=5)])
            def close(self): pass
        mx=ModuleType("mlx"); mx.core=SimpleNamespace(random=SimpleNamespace(seed=lambda _:None))
        lm=ModuleType("mlx_lm"); lm.stream_generate=lambda *a,**k:Stream()
        utils=ModuleType("mlx_lm.sample_utils"); utils.make_sampler=lambda **kw:None
        tokenizer=SimpleNamespace(apply_chat_template=lambda messages,**kw:"CHAT: "+messages[0]["content"])
        name=list(community.MODELS)[0]
        with patch.object(community,"ROOT",Path(self.temp.name)/"models"), patch.object(community,"ready",return_value=True):
            target=community.model_path(name); target.mkdir(parents=True)
            (target/"aporia-source.json").write_text(json.dumps({"revision":"abc"}))
            with patch.object(lab,"get_model",return_value=(object(),tokenizer)),patch.dict(sys.modules,{"mlx":mx,"mlx.core":mx.core,"mlx_lm":lm,"mlx_lm.sample_utils":utils}):
                r=self.client.post("/api/generate",json={"run":self.run,"mode":"mystery","stage":-1,"geography":"Square","history":[],"trigger":"A letter:","model":name})
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["complete_premise"],"A strange letter.")
                self.assertEqual(r.json()["base"],community.source(name))
                self.assertEqual(r.json()["model_revision"],"abc")
                self.assertTrue(r.json()["prompt"].startswith("CHAT: "))
    def test_mediation_pipeline(self):
        calls=[]
        class Stream:
            def __init__(self,text): self.text=text
            def __iter__(self): return iter([SimpleNamespace(text=self.text,generation_tokens=9)])
            def close(self): pass
        def generate(model, tokenizer, **kwargs):
            calls.append((model,kwargs["prompt"]))
            return Stream("bronze rings; a leafy stone; possible resting place" if model=="mediator" else "Which stone wears a ring?")
        mx=ModuleType("mlx"); mx.core=SimpleNamespace(random=SimpleNamespace(seed=lambda _:None))
        lm=ModuleType("mlx_lm"); lm.stream_generate=generate
        utils=ModuleType("mlx_lm.sample_utils"); utils.make_sampler=lambda **kw:None
        tokenizer=SimpleNamespace(apply_chat_template=lambda messages,**kw:"CHAT: "+messages[0]["content"])
        name="lab-test"
        d={"run":self.run,"mode":"creature","stage":1,"geography":"garden, iron fence","history":[{"generated":"A creature?","response":"a leafy stone","evidence":"stone"}],"trigger":"Traces. Riddle:","model":name,"premise":"Thirteen fingers and bronze rings.","mediation_enabled":True,"mediator_model":lab.ALTERNATIVE,"seed":63}
        with patch.object(lab,"models",return_value=[name,lab.ALTERNATIVE]),patch.object(lab,"get_model",side_effect=lambda n:("mediator" if n==lab.ALTERNATIVE else "riddle",tokenizer)),patch.dict(sys.modules,{"mlx":mx,"mlx.core":mx.core,"mlx_lm":lm,"mlx_lm.sample_utils":utils}):
            preview=self.client.post("/api/preview",json=d).json()
            self.assertIn("a leafy stone",preview["mediation_prompt"])
            self.assertIn("Thirteen fingers",preview["mediation_prompt"])
            self.assertEqual(preview["chat"],False)
            result=self.client.post("/api/generate",json=d)
            self.assertEqual(result.status_code,200,result.text)
            r=result.json()
            self.assertEqual([x[0] for x in calls],["mediator","riddle"])
            self.assertEqual(r["generated"],"Which stone wears a ring?")
            self.assertEqual(r["model"],name)
            self.assertIn("bronze rings; a leafy stone",r["prompt"])
            self.assertIn("garden, iron fence",r["prompt"])
            self.assertTrue(r["prompt"].endswith("Traces. Riddle:"))
            self.assertNotIn("CHAT:",r["prompt"])
            self.assertNotIn("Thirteen fingers",r["prompt"])
            self.assertEqual(r["mediation"]["model"],lab.ALTERNATIVE)
            self.assertTrue(list((lab.ARCHIVE/self.run).glob("mediation-*.json")))
            calls.clear()
            result=self.client.post("/api/generate",json=dict(d,mediation_enabled=False))
            self.assertEqual(result.status_code,200)
            self.assertEqual([x[0] for x in calls],["riddle"])
            self.assertIsNone(result.json()["mediation"])
            self.assertIn("Thirteen fingers",result.json()["prompt"])
            self.assertEqual(self.client.post("/api/preview",json=dict(d,model=lab.ALTERNATIVE)).status_code,400)
    def test_mediation_only_between_encounters(self):
        for stage in [-1,0,4]:
            self.assertFalse(lab.mediation_active({"stage":stage,"mediation_enabled":True}))
        for stage in [1,2,3]:
            self.assertTrue(lab.mediation_active({"stage":stage,"mediation_enabled":True}))
    def test_first_mystery_encounter_uses_structured_mediation(self):
        calls=[]
        state={"event":"Seats changed orientation.","question":"What caused the change?","focus":"evidence of altered orientations","fragments":"tilted surfaces; unexpected balance"}
        class Stream:
            def __init__(self,text): self.text=text
            def __iter__(self): return iter([SimpleNamespace(text=self.text,generation_tokens=20)])
            def close(self): pass
        def generate(model, tokenizer, **kwargs):
            calls.append((model,kwargs["prompt"]))
            if model=="mediator":
                return Stream("invalid" if len(calls)==1 else json.dumps(state))
            return Stream("What leans but never falls?")
        mx=ModuleType("mlx"); mx.core=SimpleNamespace(random=SimpleNamespace(seed=lambda _:None))
        lm=ModuleType("mlx_lm"); lm.stream_generate=generate
        utils=ModuleType("mlx_lm.sample_utils"); utils.make_sampler=lambda **kw:None
        tokenizer=SimpleNamespace(apply_chat_template=lambda messages,**kw:"CHAT: "+messages[0]["content"])
        name="lab-test"
        d={"run":self.run,"mode":"mystery","stage":0,"geography":"Pedestrian square","history":[],"trigger":"Evidence. Riddle:","model":name,"premise":"Seats changed orientation.","mediation_enabled":True,"mediator_model":lab.ALTERNATIVE,"seed":63}
        with patch.object(lab,"models",return_value=[name,lab.ALTERNATIVE]),patch.object(lab,"get_model",side_effect=lambda n:("mediator" if n==lab.ALTERNATIVE else "riddle",tokenizer)),patch.dict(sys.modules,{"mlx":mx,"mlx.core":mx.core,"mlx_lm":lm,"mlx_lm.sample_utils":utils}):
            r=self.client.post("/api/generate",json=d)
        self.assertEqual(r.status_code,200,r.text)
        result=r.json()
        self.assertEqual([x[0] for x in calls],["mediator","mediator","riddle"])
        self.assertEqual(result["mediation"]["mystery_state"],state)
        self.assertIn(state["focus"],result["prompt"])
        self.assertIn("Pedestrian square",result["prompt"])
        self.assertNotIn("CHAT:",result["prompt"])
        self.assertEqual(result["model"],name)
        self.assertEqual(len(result["mediation"]["attempts"]),2)
        self.assertEqual(len(list((lab.ARCHIVE/self.run).glob("mediation-*.json"))),2)
    def test_premise_required(self):
        args={"mode":"creature","stage":0,"geography":"Park","history":[],"trigger":"Riddle:"}
        self.assertEqual(self.client.post("/api/preview",json=args).status_code,400)
        args.update(stage=-1,premise="An old premise.")
        self.assertEqual(self.client.post("/api/preview",json=args).status_code,400)
    def test_invalid_and_save(self):
        self.assertEqual(self.client.post("/api/preview",json={"mode":"bad"}).status_code,400)
        self.assertEqual(self.client.post("/api/save",json={"run":"../evil"}).status_code,400)
        self.assertEqual(self.client.get("/").status_code,200)
        result=self.client.post("/api/save",json={"run":self.run,"stage":0})
        self.assertEqual(result.status_code,200)
        self.assertTrue((lab.ARCHIVE/self.run/"comparison.json").exists())
if __name__=="__main__": unittest.main()
