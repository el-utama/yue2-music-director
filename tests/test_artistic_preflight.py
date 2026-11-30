import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import artistic_preflight as ap, native_draft as nd
from yue2_music_director.cli import main
from yue2_music_director.phonetic_lyrics import load
from test_intent_revision import plan
from test_lyric_fit import ABC, LYRICS, DICT


BRIEF = {"title": "Original synthetic example", "style": "English acoustic folk",
         "lyrics": LYRICS, "language": "en", "seed": 137, "duration_seconds": 30}
INTENT = {"schema": "artist-intent-v1", "route": "explicit_score", "concept": "Night",
          "emotional_arc": "Quiet to hopeful", "performance": "Gentle",
          "section_purposes": {"verse#1": "Opening", "chorus#1": "Hook"},
          "constraints": {}, "retain_soft_flags": {}, "follow_lyrics": False,
          "budget": {"score_jobs": 0, "song_jobs": 1, "recognition_calls": 1}}


class ArtisticPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = load(DICT)

    def prepare(self, brief=BRIEF, intent=INTENT, abc=ABC, spec=None):
        return ap.prepare(brief, intent, abc, plan() if spec is None else spec, self.lexicon)

    def test_proposed_pair_request_identity(self):
        r = self.prepare()
        self.assertEqual(r["status"], "pair_proposed_offline", r["reasons"])
        self.assertEqual(r["request_difference_fields"], ["abc"])
        self.assertEqual(r["candidate_abc"], ABC.replace('"Dm"D16|', '"Dm"D8D8|', 1))
        common = nd.request_for(BRIEF)
        self.assertEqual(r["common_request_sha256"], nd.digest(nd._canonical(common)))
        for key, score in (("baseline", ABC), ("candidate", r["candidate_abc"])):
            self.assertEqual(r["arms"][key]["request_sha256"],
                             nd.digest(nd._canonical({**common, "abc": score})))
            self.assertEqual(r["arms"][key]["production_review"]["decision"], "retain")
        self.assertNotEqual(r["arms"]["baseline"]["request_sha256"], r["arms"]["candidate"]["request_sha256"])
        self.assertFalse(r["render_authorized"])
        self.assertFalse(r["execution_ready"])
        self.assertFalse(r["native_midi_verified"])
        self.assertEqual(r["actual_song_jobs"], 0)
        self.assertEqual(r, self.prepare())

    def test_reject_unjustified_stale_or_wrong_route(self):
        spec = plan()
        spec["rubric"]["items"][0]["check"]["target"] = 3
        for r, reason in (
            (self.prepare(spec=spec), "no_justified_revision"),
            (self.prepare(abc=ABC+"\n"), "no_justified_revision"),
            (self.prepare(brief={**BRIEF, "lyrics": LYRICS+"\n"}), "no_justified_revision"),
            (self.prepare(brief={**BRIEF, "language": "id"}), "brief_plan_language_mismatch"),
            (self.prepare(intent={**INTENT, "route": "auto"}), "explicit_score_route_required"),
        ):
            self.assertEqual(r["reasons"], [reason])
            self.assertIsNone(r["candidate_abc"])
            self.assertIsNone(r["arms"])

    def test_production_constraints_not_bypassed(self):
        intent = copy.deepcopy(INTENT)
        intent["constraints"] = {"tempo_bpm": {"mode": "must", "value": 100}}
        r = self.prepare(intent=intent)
        self.assertEqual(r["reasons"], ["production_score_review_stopped"])
        self.assertIsNone(r["candidate_abc"])
        self.assertFalse(r["render_authorized"])

    def test_cli_exclusive_output_no_calls(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client, \
             patch.object(nd, "execute", side_effect=AssertionError("native execution")):
            root = Path(tmp)
            a, b, i, p, out = [root/name for name in ("score.abc", "brief.json", "intent.json", "plan.json", "out.json")]
            a.write_bytes(ABC.encode())
            for path, value in ((b, BRIEF), (i, INTENT), (p, plan())):
                path.write_text(json.dumps(value), encoding="utf-8")
            before = {path: path.read_bytes() for path in (a, b, i, p)}
            args = ["artistic-preflight", str(a), "--brief", str(b), "--intent", str(i),
                    "--plan", str(p), "--dictionary-dir", str(DICT), "--out", str(out)]
            self.assertEqual(main(args), 0)
            saved = out.read_bytes()
            self.assertEqual(json.loads(saved)["status"], "pair_proposed_offline")
            self.assertEqual(main(args), 2)
            self.assertEqual(out.read_bytes(), saved)
            self.assertEqual(before, {path: path.read_bytes() for path in before})
            client.assert_not_called()
