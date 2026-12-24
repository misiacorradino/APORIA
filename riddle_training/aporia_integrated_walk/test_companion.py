"""Integration tests with deterministic stub outputs, not MLX inference."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import lab, companion

class CompanionIntegration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.archive=patch.object(lab,"ARCHIVE",Path(self.temp.name))
        self.archive.start()
        self.client=TestClient(lab.app)
        self.run=self.client.post("/api/new").json()["run"]
        self.folder=lab.ARCHIVE/self.run
        self.generation={"id":"a"*32,"mode":"mystery","stage":1,
            "generated":"Three rings sit over a silent stone. Where is the missing echo?",
            "geography":"Pedestrian square, stone walls.", "premise":"The square lost its echo.",
            "history":[{"generated":"A riddle?","response":"A broken sign.","evidence":"a missing letter"}],"seed":63}
        lab.write_json(self.folder/("generation-"+self.generation["id"]+".json"),self.generation)
        self.request={"run":self.run,"generation_id":self.generation["id"],"model":"ArityFlow RolePlay","companion":"Bird","voice":True}
        self.selection=json.dumps({"fixed":30,"interpreted":"shaped like a ring","rule":1,"fixed_evidence":"Three rings","interpreted_evidence":"rings","reverse":False})
    def tearDown(self):
        self.archive.stop();self.temp.cleanup()
    def ask(self, outputs):
        calls=[]
        def fake(name, prompt, seed, temp, limit):
            calls.append((name,prompt,seed,temp,limit))
            return {"raw_generated":outputs[len(calls)-1]}
        with patch.object(lab.community,"ready",return_value=True),patch.object(lab,"companion_generate",side_effect=fake):
            r=self.client.post("/api/companion",json=self.request)
        self.assertEqual(r.status_code,200,r.text)
        return r.json(),calls
    def test_extract_retry_then_voice_fallback(self):
        r,calls=self.ask(["not JSON",self.selection,"We see something repeated","A ring"])
        self.assertEqual(len(calls),4)
        self.assertEqual(r["status"],"rule")
        self.assertEqual(r["generation_id"],self.generation["id"])
        self.assertIn("possible witness",r["rule_hint"])
        self.assertIn("a missing letter",calls[0][1])
        self.assertIn("The square lost its echo.",calls[0][1])
        self.assertIn(self.generation["generated"],calls[0][1])
        self.assertNotIn("covered in dust",calls[0][1])
        self.assertIn("repeated",r["hint"]);self.assertIn("shaped like a ring",r["hint"])
        self.assertEqual(len(list(self.folder.glob("hint-*.json"))),1)
    def test_voice_success_and_approximate_quotes(self):
        s=json.loads(self.selection);s["fixed_evidence"]="repetition"
        r,calls=self.ask([json.dumps(s),"Observe something repeated in relation to something shaped like a ring; perhaps it is a witness."])
        self.assertEqual(r["status"],"expressed")
        self.assertFalse(r["selected"]["evidence_exact"])
        self.assertTrue(r["warnings"])
        self.assertEqual(len(calls),2)
    def test_rule_only_and_no_valid_selection(self):
        self.request["voice"]=False
        r,calls=self.ask([self.selection])
        self.assertEqual(len(calls),1);self.assertEqual(r["status"],"rule")
        r,calls=self.ask(["{}", "not JSON"])
        self.assertEqual(r["status"],"extraction_failed");self.assertFalse(r["hint"])
    def test_no_hint_for_opening_or_unknown_riddle(self):
        self.generation["stage"]=-1
        lab.write_json(self.folder/("generation-"+self.generation["id"]+".json"),self.generation)
        self.assertEqual(self.client.post("/api/companion",json=self.request).status_code,400)
        self.request["generation_id"]="b"*32
        self.assertEqual(self.client.post("/api/companion",json=self.request).status_code,400)
    def test_alternate_character_and_stage(self):
        self.generation["stage"]=3
        lab.write_json(self.folder/("generation-"+self.generation["id"]+".json"),self.generation)
        self.request.update(companion="Twins",model="RP Mahou",voice=False)
        r,calls=self.ask([self.selection])
        self.assertEqual(r["selected"]["operation"],"Contrast")
        self.assertIn("possible explanation",r["rule_hint"])
        self.assertEqual(calls[0][0],"RP Mahou")

if __name__=="__main__":unittest.main()
