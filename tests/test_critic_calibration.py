import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import critic_calibration as cc, human_feedback as hf
from yue2_music_director import native_draft as nd, retained_source as rs
from yue2_music_director.cli import main
from test_cover_art import make_song


class CriticCalibrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.parent = make_song(self.repo, "fixture", True)
        self.source = rs.load(self.repo, "fixture")
        self.identity = hf.identity(self.source)
        self.payload = {"kind": "listening", "ratings": dict.fromkeys(hf.DIMENSIONS, "good"),
                        "observations": "Whole-take fixture rating", "confirmed_preferences": [],
                        "inferred_preferences": []}
        hf.append(self.repo, "fixture", self.identity, self.payload)

    def annotations(self, *items):
        return {"schema": cc.ANNOTATION_SCHEMA, "source": self.identity,
                "listening_packet_sha256": self.source["result"]["listening_packet_sha256"],
                "items": list(items)}

    def test_no_annotation_does_not_infer_agreement(self):
        r = cc.inspect(self.repo, "fixture")
        self.assertEqual(r["status"], "human_excerpt_annotations_missing")
        self.assertEqual(r["counts"], {"agree": 0, "disagree": 0, "uncertain": 0,
                                      "model_unknown": 12, "unannotated": 2})
        self.assertEqual(r["human_whole_take_listening"][0]["ratings"]["vocals"], "good")
        self.assertEqual(r["asr_diagnostic"]["wer"]["disagreement_rate"], 0)
        self.assertFalse(r["technical"]["headroom_pass"])
        self.assertFalse(r["artistic_acceptance"])

    def test_explicit_agreement_disagreement_and_unknown(self):
        a = self.annotations(
            {"excerpt": 1, "field": "VOCAL", "verdict": "agree", "observation": "Soft delivery"},
            {"excerpt": 2, "field": "VOCAL", "verdict": "disagree", "observation": "Strong delivery"},
            {"excerpt": 1, "field": "TAIL", "verdict": "uncertain", "observation": "Not assessed"})
        r = cc.inspect(self.repo, "fixture", a)
        self.assertEqual(r["status"], "annotated_pilot")
        self.assertEqual(r["counts"]["agree"], 1)
        self.assertEqual(r["counts"]["disagree"], 1)
        self.assertEqual(r["counts"]["model_unknown"], 12)
        self.assertEqual(r["counts"]["unannotated"], 0)
        self.assertEqual(sum(r["counts"].values()), 14)
        self.assertEqual(r["critic_calls"], 0)

    def test_reject_identity_unknown_claim_and_duplicate(self):
        good = {"excerpt": 1, "field": "VOCAL", "verdict": "agree", "observation": "Fixture"}
        for a in (self.annotations(good, good),
                  self.annotations({**good, "field": "TAIL"}),
                  self.annotations({**good, "excerpt": 3}),
                  {**self.annotations(good), "listening_packet_sha256": "0"*64},
                  {**self.annotations(good), "source": {**self.identity, "audio_sha256": "0"*64}}):
            with self.assertRaises(ValueError):
                cc.inspect(self.repo, "fixture", a)

    def test_tampered_retained_audio_and_receipt_refused(self):
        raw = self.source["root"]/"production/neutral-listening/arm-1-part-1.txt"
        original = raw.read_bytes()
        raw.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            cc.inspect(self.repo, "fixture")
        raw.write_bytes(original)
        self.source["audio"].write_bytes(b"changed")
        with self.assertRaises(ValueError):
            cc.inspect(self.repo, "fixture")

    def test_cli_preserves_all_inputs_and_no_inference(self):
        before = {p: nd._sha(p) for p in (self.repo/"results").rglob("*") if p.is_file()}
        out = self.repo/"report.json"
        args = ["critic-calibration", "--repo", str(self.repo), "--job", "fixture",
                "--out", str(out)]
        with patch("yue2_music_director.cli.Client") as client, \
             patch.object(rs.cc, "prepare", side_effect=AssertionError("provider replay")), \
             patch.object(rs.ld, "listen", side_effect=AssertionError("critic replay")):
            self.assertEqual(main(args), 0)
            saved = out.read_bytes()
            self.assertEqual(json.loads(saved)["source"], self.identity)
            self.assertEqual(main(args), 2)
            self.assertEqual(out.read_bytes(), saved)
            client.assert_not_called()
        self.assertEqual(before, {p: nd._sha(p) for p in (self.repo/"results").rglob("*") if p.is_file()})
