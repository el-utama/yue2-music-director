import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import intent_revision as rev
from yue2_music_director.cli import main
from yue2_music_director.phonetic_lyrics import load
from test_lyric_fit import ABC, LYRICS, DICT


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check(id, priority, section, target, op="ge"):
    return {"id": id, "priority": priority, "intent": "Synthetic test intent",
            "planned_decision": "Compare the declared score property",
            "check": {"kind": "section", "voice": "Vocal", "field": "attack_count",
                      "section": section, "op": op, "target": target}}


def plan(*extra):
    return {"schema": rev.SCHEMA, "parent_score_sha256": digest(ABC),
            "lyrics_sha256": digest(LYRICS), "language": "en",
            "target_section": "verse#1", "protected_sections": ["chorus#1"],
            "constraints": {}, "max_seconds": 4,
            "rubric": {"schema": "score-intent-rubric-v1", "items": [
                check("capacity", "must", "verse#1", 2),
                check("hook", "must", "chorus#1", 2, "eq"), *extra]}}


class IntentRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = load(DICT)

    def test_candidate_resolves_intent_without_regression(self):
        r = rev.compare(ABC, LYRICS, plan(), self.lexicon)
        self.assertEqual(r["status"], "candidate_for_review", r["reasons"])
        self.assertEqual(r["candidate_abc"], ABC.replace('"Dm"D16|', '"Dm"D8D8|', 1))
        self.assertEqual([(x["before"], x["after"]) for x in r["transitions"]],
                         [("not_met", "met"), ("met", "met")])
        self.assertFalse(r["revision_authorized"])
        self.assertFalse(r["render_authorized"])
        self.assertFalse(r["artistic_acceptance"])

    def test_regression_and_deferred_must_block(self):
        regression = check("keep_single_attack", "prefer", "verse#1", 1, "eq")
        deferred = {"id": "delivery", "priority": "must", "intent": "Clear vocal",
                    "planned_decision": "Listen", "check": {"kind": "deferred", "reason": "vocal_delivery"}}
        for spec, reason in ((plan(regression), "rubric_status_regression"),
                             (plan(deferred), "mandatory_checks_unmet_or_unknown")):
            r = rev.compare(ABC, LYRICS, spec, self.lexicon)
            self.assertEqual(r["status"], "retain_baseline")
            self.assertIn(reason, r["reasons"])
            self.assertIsNone(r["candidate_abc"])
        r = rev.compare(ABC, LYRICS, plan({**deferred, "priority": "prefer"}), self.lexicon)
        self.assertEqual(r["status"], "candidate_for_review")
        self.assertEqual(r["transitions"][-1]["stage"], "audio")
        self.assertEqual(r["transitions"][-1]["after"], "unknown")

    def test_stale_and_invalid_scope(self):
        r = rev.compare(ABC + "\n", LYRICS, plan(), self.lexicon)
        self.assertEqual(r["reasons"], ["parent_fingerprint_mismatch"])
        r = rev.compare(ABC, LYRICS + "\n", plan(), self.lexicon)
        self.assertEqual(r["reasons"], ["parent_fingerprint_mismatch"])
        spec = plan()
        spec["protected_sections"] = ["bridge#1"]
        r = rev.compare(ABC, LYRICS, spec, self.lexicon)
        self.assertEqual(r["reasons"], ["unknown_target_or_protected_section"])
        spec["protected_sections"] = ["verse#1"]
        with self.assertRaises(ValueError):
            rev.compare(ABC, LYRICS, spec, self.lexicon)

    def test_no_resolved_target_and_hard_violation(self):
        spec = plan()
        spec["rubric"]["items"][0]["check"]["target"] = 3
        r = rev.compare(ABC, LYRICS, spec, self.lexicon)
        self.assertIn("no_target_check_resolved", r["reasons"])
        self.assertIsNone(r["candidate_abc"])
        spec = plan()
        spec["max_seconds"] = 1
        r = rev.compare(ABC, LYRICS, spec, self.lexicon)
        self.assertEqual(r["reasons"], ["baseline_score_blocked_or_unassessed"])
        spec = plan()
        spec["rubric"]["items"][0]["check"]["target"] = 1
        self.assertEqual(rev.compare(ABC, LYRICS, spec, self.lexicon)["reasons"],
                         ["no_unmet_target_score_check"])

    def test_cli_no_mutation_or_calls(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            p = Path(tmp)
            a, l, s, o = p/"a.abc", p/"l.txt", p/"plan.json", p/"out.json"
            a.write_bytes(ABC.encode()); l.write_bytes(LYRICS.encode())
            s.write_text(json.dumps(plan()), encoding="utf-8")
            args = ["intent-revision-preview", str(a), "--lyrics", str(l),
                    "--plan", str(s), "--dictionary-dir", str(DICT), "--out", str(o)]
            self.assertEqual(main(args), 0)
            saved = o.read_bytes()
            self.assertEqual(json.loads(saved)["status"], "candidate_for_review")
            self.assertEqual(main(args), 2)
            self.assertEqual(o.read_bytes(), saved)
            self.assertEqual(a.read_bytes(), ABC.encode())
            self.assertEqual(l.read_bytes(), LYRICS.encode())
            self.assertEqual(json.loads(s.read_text(encoding="utf-8")), plan())
            client.assert_not_called()
