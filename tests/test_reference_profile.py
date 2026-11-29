import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from yue2_music_director import reference_profile as rp, knowledge_bank as kb

REPO=Path(__file__).resolve().parents[1]
ROOT=REPO/"data/knowledge_bank"


class ReferenceProfileTests(unittest.TestCase):
    def test_real_reference_profile(self):
        report=rp.profile(ROOT)
        self.assertEqual(report,rp.profile(ROOT))
        self.assertEqual(report["overall_descriptive_only"]["works"],12)
        self.assertEqual({k:v["works"] for k,v in report["by_manifest_genre"].items()},
                         {"Canzonet":6,"Lied":5,"Parlour song":1})
        manifest=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
        self.assertEqual({r["work_id"]:r["asset_hashes"]["score"] for r in report["works"]},
                         {r["work_id"]:r["assets"]["score"]["git_blob_sha"] for r in manifest["works"]})
        self.assertEqual(report["overall_descriptive_only"]["metrics"]["vocal_pitch_range_semitones"]["n"],12)
        self.assertFalse(report["native_score_thresholds_calibrated"])
        self.assertFalse(report["artistic_acceptance"])
        print("HISTORICAL REFERENCE PROFILE:",json.dumps(
            {k:{"works":v["works"],"metrics":v["metrics"]} for k,v in report["by_manifest_genre"].items()},
            sort_keys=True))

    def test_missing_values_are_not_zero(self):
        rows=[{"work_id":"a","metrics":{"x":0}},
              {"work_id":"b","metrics":{"x":None}},
              {"work_id":"c","metrics":{"x":2}}]
        self.assertEqual(rp._distribution(rows,"x"),
                         {"n":2,"missing_work_ids":["b"],"min":0,"median":1,"max":2})
        self.assertIsNone(rp._distribution([],"x")["median"])

    def test_tampered_asset_rejected_and_no_database(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/"corpus"
            shutil.copytree(ROOT,root)
            manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
            target=root/manifest["works"][0]["assets"]["score"]["file"]
            target.write_bytes(target.read_bytes()+b"tampered")
            with self.assertRaisesRegex(ValueError,"checksum"):
                rp.profile(root)
            self.assertFalse((root/"knowledge-bank.sqlite").exists())

    def test_read_only_cli_without_build(self):
        with tempfile.TemporaryDirectory() as temp:
            repo=Path(temp)
            root=repo/"data/knowledge_bank"
            shutil.copytree(ROOT,root)
            out=StringIO()
            with patch("sys.argv",["knowledge","--repo",str(repo),"--reference-profile"]), redirect_stdout(out):
                self.assertEqual(kb.main(),0)
            self.assertEqual(json.loads(out.getvalue())["schema"],rp.SCHEMA)
            self.assertFalse((repo/"local").exists())
