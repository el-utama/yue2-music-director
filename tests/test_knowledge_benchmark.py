import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from yue2_music_director import knowledge_bank as kb, knowledge_benchmark as bm

ROOT=Path(__file__).resolve().parents[1]/"data/knowledge_bank"
FIXTURE=ROOT/"retrieval-benchmark-v1.json"


class KnowledgeBenchmarkTests(unittest.TestCase):
    def test_real_corpus_diagnostic_and_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"bank.sqlite"
            kb.build(ROOT,db)
            original=db.read_bytes()
            report=bm.evaluate(db,FIXTURE)
            self.assertEqual(report,bm.evaluate(db,FIXTURE))
            self.assertEqual(db.read_bytes(),original)
            self.assertEqual(report["corpus_works"],12)
            self.assertEqual(report["summary"]["identity"]["successes"],3)
            self.assertEqual(report["summary"]["lexical"]["successes"],5)
            self.assertEqual(report["summary"]["paraphrase"]["cases"],4)
            self.assertEqual(report["summary"]["negative"]["cases"],3)
            self.assertEqual(report["summary"]["exploratory"]["scored"],0)
            self.assertFalse(report["artistic_acceptance"])
            self.assertEqual(report["provider_calls"],0)
            self.assertEqual(report["studio_calls"],0)
            print("HISTORICAL RETRIEVAL BENCHMARK:",json.dumps(report["summary"],sort_keys=True),flush=True)

    def test_changed_fixture_identity_and_missing_index_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"bank.sqlite"
            kb.build(ROOT,db)
            original=db.read_bytes()
            fixture=Path(tmp)/"benchmark.json"
            value=json.loads(FIXTURE.read_text(encoding="utf-8"))
            value["corpus"][0]["assets"]["score"]="0"*40
            fixture.write_text(json.dumps(value),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"exact twelve-work"):
                bm.evaluate(db,fixture)
            self.assertEqual(db.read_bytes(),original)
            with self.assertRaises(Exception):
                bm.evaluate(Path(tmp)/"missing.sqlite",FIXTURE)
            self.assertFalse((Path(tmp)/"missing.sqlite").exists())

    def test_metrics_do_not_treat_exploratory_probe_as_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"bank.sqlite"
            kb.build(ROOT,db)
            with patch.object(kb,"retrieve",return_value=[]):
                result=bm.evaluate(db,FIXTURE)
            self.assertEqual(result["summary"]["identity"]["successes"],0)
            self.assertEqual(result["summary"]["negative"]["successes"],3)
            self.assertIsNone(result["summary"]["exploratory"]["success_rate"])
