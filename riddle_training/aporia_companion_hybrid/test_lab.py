import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import lab
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.p=patch.object(lab,"ARCHIVE",Path(self.temp.name));self.p.start()
        self.client=TestClient(lab.app)
        self.run=self.client.post("/api/new").json()["run"]
        self.d={"run":self.run,"companion":"Twins","riddle":"Ashes are above me and dust is below.","geography":"Square and bench","goal":"the creature's appearance","stage":"Appearance","features":lab.FEATURES,"rules":[list(r) for r in lab.RULES["Twins"]],"model":"RP Mahou","selection":{"fixed":1,"interpreted":"covered in dust","rule":0,"fixed_evidence":"above me","interpreted_evidence":"dust","reverse":False}}
    def tearDown(self):
        self.p.stop();self.temp.cleanup()
    def test_rule_without_model(self):
        with patch.object(lab,"run_hint",side_effect=AssertionError("Model must not run")):
            r=self.client.post("/api/rule",json=self.d)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["selection"]["feature_a"],"elevated")
            self.assertEqual(r.json()["hint"],"Look for something that appears both elevated and covered in dust; let it suggest the creature's appearance.")
            self.assertEqual(r.json()["generation_seconds"],0)
    def test_structured(self):
        raw='{"fixed":1,"interpreted":"covered in dust","rule":0,"fixed_evidence":"above me","interpreted_evidence":"dust","reverse":false}'
        with patch.object(lab,"run_hint",return_value={"raw_generated":raw,"model":"RP Mahou","prompt":"test"}):
            r=self.client.post("/api/structured",json=self.d)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["selection"]["feature_b"],"covered in dust")
    def test_reject_invalid(self):
        for raw in ['not json','{"fixed":99,"interpreted":"covered in dust","rule":0,"fixed_evidence":"above me","interpreted_evidence":"dust"}','{"fixed":1,"interpreted":"covered in dust","rule":0,"fixed_evidence":"invented","interpreted_evidence":"dust"}']:
            with patch.object(lab,"run_hint",return_value={"raw_generated":raw,"model":"RP Mahou","prompt":"test"}):
                r=self.client.post("/api/structured",json=self.d)
                self.assertEqual(r.status_code,200,r.text)
                self.assertIsNone(r.json()["selection"]);self.assertIn("validation_error",r.json())
    def test_bad_rule(self):
        self.assertEqual(self.client.post("/api/rule",json=dict(self.d,rules=[["bad","{a.__class__}"]])).status_code,400)
    def test_expression(self):
        with patch.object(lab,"run_hint",return_value={"hint":"Look for something buried yet elevated.","model":"RP Mahou"}) as m:
            r=self.client.post("/api/expression",json=self.d)
            self.assertEqual(r.status_code,200,r.text)
            self.assertIn("elevated and covered in dust",m.call_args.args[1])
            self.assertIn("the creature's appearance",m.call_args.args[1])
    def test_duplicates(self):
        for phrase in ("dusty"," ELEVATED ","human like"):
            d=dict(self.d,selection=dict(self.d["selection"],interpreted=phrase))
            self.assertEqual(self.client.post("/api/rule",json=d).status_code,400)
    def test_reverse(self):
        d=dict(self.d,selection=dict(self.d["selection"],reverse=True))
        r=self.client.post("/api/rule",json=d)
        self.assertEqual(r.json()["selection"]["feature_a"],"covered in dust")
        self.assertEqual(r.json()["selection"]["feature_b"],"elevated")
    def test_prompt_has_journey_context_and_both_sources(self):
        d=dict(self.d,premise="A creature with feathers.",memory="A stone pillar.")
        p=lab.extraction_prompt(d)
        for t in ("ONE fixed","ONE additional","A creature with feathers.","A stone pillar.","fixed_evidence","interpreted_evidence"):
            self.assertIn(t,p)
    def test_save(self):
        self.assertEqual(self.client.post("/api/save",json={"run":self.run,"records":[]}).status_code,200)
        self.assertTrue((lab.ARCHIVE/self.run/"comparison.json").exists())
        self.assertEqual(self.client.get("/").status_code,200)
if __name__=="__main__": unittest.main()
