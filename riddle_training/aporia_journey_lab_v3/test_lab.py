"""Standard-library prompt tests; no Apple MLX model required."""
import tempfile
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
