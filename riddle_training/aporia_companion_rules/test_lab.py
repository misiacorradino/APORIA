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
        self.d={"run":self.run,"companion":"Twins","riddle":"Ashes are above me and dust is below.","geography":"Square and bench","goal":"the creature's appearance","stage":"Appearance","features":lab.FEATURES,"rules":[list(r) for r in lab.RULES["Twins"]],"model":"RP Mahou","selection":{"a":0,"b":1,"rule":0,"evidence":"above me"}}
    def tearDown(self):
        self.p.stop();self.temp.cleanup()
    def test_rule_without_model(self):
        with patch.object(lab,"run_hint",side_effect=AssertionError("Model must not run")):
            r=self.client.post("/api/rule",json=self.d)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["selection"]["feature_a"],"buried")
            self.assertEqual(r.json()["hint"],"Look for something that appears both buried and elevated; let it suggest the creature's appearance.")
            self.assertEqual(r.json()["generation_seconds"],0)
    def test_structured(self):
        raw='{"a":0,"b":1,"rule":0,"evidence":"above me"}'
        with patch.object(lab,"run_hint",return_value={"raw_generated":raw,"model":"RP Mahou","prompt":"test"}):
            r=self.client.post("/api/structured",json=self.d)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["selection"]["feature_b"],"elevated")
    def test_reject_invalid(self):
        for raw in ['not json','{"a":99,"b":1,"rule":0,"evidence":"above me"}','{"a":0,"b":1,"rule":0,"evidence":"invented"}']:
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
            self.assertIn("buried and elevated",m.call_args.args[1])
            self.assertIn("the creature's appearance",m.call_args.args[1])
    def test_save(self):
        self.assertEqual(self.client.post("/api/save",json={"run":self.run,"records":[]}).status_code,200)
        self.assertTrue((lab.ARCHIVE/self.run/"comparison.json").exists())
        self.assertEqual(self.client.get("/").status_code,200)
if __name__=="__main__": unittest.main()
