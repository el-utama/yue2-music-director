import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from yue2_music_director.composer_benchmark import run, summarize
from yue2_music_director.cli import main

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/"data/knowledge_bank/composer-intent-benchmark-v1.json"


class ComposerBenchmarkTests(unittest.TestCase):
    def test_frozen_cases_and_provenance(self):
        before=FIXTURE.read_bytes()
        result=run(FIXTURE)
        self.assertEqual(result,run(FIXTURE))
        self.assertEqual(FIXTURE.read_bytes(),before)
        self.assertEqual(result["summary"]["cases"],24)
        self.assertEqual(result["real_score_cases"],0)
        manifest=json.loads((ROOT/"data/knowledge_bank/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual({x["work_id"]:x["score_blob_sha"] for x in result["unavailable_reference_scores"]},
                         {w["work_id"]:w["assets"]["score"]["git_blob_sha"] for w in manifest["works"]})
        self.assertFalse(result["artistic_acceptance"])
        print("COMPOSER INTENT BENCHMARK:",json.dumps(result["summary"],sort_keys=True))
        print("COMPOSER INTENT CASES:",json.dumps([{k:r[k] for k in ("id","expected","actual","match")} for r in result["cases"] if not r["match"]],sort_keys=True))
        # Report disagreements rather than tune the implementation to force a pass.
        self.assertEqual(sum(sum(v.values()) for v in result["summary"]["status_matrix_expected_by_actual"].values()),24)
        self.assertEqual(result["provider_calls"],0)
        self.assertEqual(result["studio_calls"],0)

    def test_confusion_matrix_reports_errors(self):
        rows=[]
        for e,a in (("met","not_met"),("not_met","met"),("met","unknown"),("unknown","met"),("unknown","unknown")):
            rows.append({"expected":{"status":e},"actual":{"status":a},"match":e==a,
                         "observed_match":True,"report_status_match":True})
        s=summarize(rows)
        for field in ("false_positive","false_negative","unexpected_abstention","unsupported_assertion","correct_abstention"):
            self.assertEqual(s[field],1)

    def test_cli_exclusive_and_invalid_fixture(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            root=Path(tmp)
            out=root/"out.json"
            args=["composer-benchmark","--fixture",str(FIXTURE),"--out",str(out)]
            self.assertEqual(main(args),0)
            before=out.read_bytes()
            self.assertEqual(main(args),2)
            self.assertEqual(out.read_bytes(),before)
            bad=root/"bad.json"
            data=json.loads(FIXTURE.read_text(encoding="utf-8"))
            data["cases"].append(data["cases"][0])
            bad.write_text(json.dumps(data),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"duplicate"):
                run(bad)
            client.assert_not_called()
