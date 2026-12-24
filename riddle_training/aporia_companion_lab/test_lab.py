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
        self.d={"run":self.run,"companion":"Twins","riddle":"Ashes above me.","geography":"Square and bench","mode":"Creature","stage":"Appearance","premise":"Thirteen fingers.","memory":"Stone pillar","model":"RP Mahou"}
    def tearDown(self):
        self.p.stop();self.temp.cleanup()
    def test_preview(self):
        r=self.client.post("/api/preview",json=self.d)
        self.assertEqual(r.status_code,200)
        for word in ["Ashes above me.","Square and bench","Thirteen fingers.","Stone pillar","Twins"]:
            self.assertIn(word,r.json()["prompt"])
    def test_characters(self):
        prompts=[lab.make_prompt(dict(self.d,companion=c)) for c in lab.COMPANIONS]
        self.assertEqual(len(set(prompts)),3)
        self.assertTrue(all("Ashes above me." in p for p in prompts))
    def test_invalid(self):
        self.assertEqual(self.client.post("/api/preview",json=dict(self.d,riddle="")).status_code,400)
        self.assertEqual(self.client.post("/api/hint",json=dict(self.d,run="../bad")).status_code,400)
    def test_hint_archive(self):
        with patch.object(lab,"run_hint",return_value={"hint":"Look for two stones.","model":"RP Mahou"}):
            r=self.client.post("/api/hint",json=self.d)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["hint"],"Look for two stones.")
            self.assertEqual(r.json()["input"]["riddle"],self.d["riddle"])
            self.assertEqual(len(list((lab.ARCHIVE/self.run).glob("hint-*.json"))),1)
    def test_save(self):
        self.assertEqual(self.client.post("/api/save",json={"run":self.run,"comparisons":[]}).status_code,200)
        self.assertTrue((lab.ARCHIVE/self.run/"comparison.json").exists())
        self.assertEqual(self.client.get("/").status_code,200)
if __name__=="__main__": unittest.main()
