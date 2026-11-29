import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from yue2_music_director import knowledge_bank as kb, concept_retrieval as cr
from yue2_music_director import knowledge_benchmark as bm, creative_knowledge as ck

ROOT=Path(__file__).resolve().parents[1]/"data/knowledge_bank"


class ConceptRetrievalTests(unittest.TestCase):
    def test_concepts_are_bounded_exact_token_matches(self):
        self.assertIn("concealment", cr.concepts("Never told"))
        self.assertNotIn("sea", cr.concepts("season"))
        self.assertNotIn("affection", cr.concepts("loveless"))
        self.assertEqual(cr.concepts("blockchain encryption"),set())
        self.assertEqual(cr.concepts("nostalgia"),{"longing"})
        self.assertEqual(cr.concepts("tempests storms"),{"hardship"})
        self.assertEqual(cr.concepts("affection affection"),{"affection"})

    def test_real_comparison_no_writes_or_production_policy_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"bank.sqlite"
            kb.build(ROOT,db)
            original=db.read_bytes()
            report=bm.compare(db,ROOT/"retrieval-benchmark-v1.json",ROOT/"retrieval-probes-v1.json")
            self.assertEqual(report,bm.compare(db,ROOT/"retrieval-benchmark-v1.json",ROOT/"retrieval-probes-v1.json"))
            self.assertEqual(db.read_bytes(),original)
            for group in ("identity","lexical","negative"):
                self.assertEqual(report["baseline"]["summary"][group],report["concept"]["summary"][group])
            self.assertGreater(report["concept"]["summary"]["paraphrase"]["successes"],
                               report["baseline"]["summary"]["paraphrase"]["successes"])
            self.assertFalse(report["production_policy_changed"])
            self.assertFalse(report["artistic_acceptance"])
            self.assertEqual(cr.retrieve(db,"affection blockchain","lyricist"),[])
            self.assertEqual(cr.retrieve(db,"oceanic cryptocurrency","lyricist"),[])
            self.assertEqual(cr.retrieve(db,"modern trap 808 drill","composer"),[])
            rows=cr.retrieve(db,"unspoken affection concealed sorrow","lyricist")
            self.assertTrue(rows)
            for row in rows:
                self.assertEqual(row["work"]["language"],"en")
                self.assertNotIn("lyrics",row)
                self.assertGreaterEqual(len(row["retrieval"]["shared_concepts"]),2)
            with patch.object(cr,"retrieve",side_effect=AssertionError("production must not use candidate")):
                self.assertEqual(ck.snapshot(db,"home")["schema"],ck.VERSION)
            print("CONCEPT COMPARISON:",json.dumps({key:report[key]["summary"] for key in
                   ("baseline","concept","additional_baseline","additional_concept")},sort_keys=True),flush=True)

    def test_preserve_lexical_order_and_validate_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"bank.sqlite"
            kb.build(ROOT,db)
            for role in ("composer","lyricist"):
                hits=kb.retrieve(db,"Haydn",role)
                candidate=cr.retrieve(db,"Haydn",role)
                self.assertEqual(hits,[{k:v for k,v in x.items() if k!="retrieval"} for x in candidate])
            for query,role,limit in (("","lyricist",3),("love","reviewer",3),("love","lyricist",21)):
                with self.assertRaises(ValueError):
                    cr.retrieve(db,query,role,limit)
