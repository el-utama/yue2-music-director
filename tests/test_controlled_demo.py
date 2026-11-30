import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import artistic_pair as pair, controlled_demo as demo, native_draft as nd

ROOT = Path(__file__).resolve().parents[1]


class ControlledDemoTests(unittest.TestCase):
    def test_frozen_musical_hypothesis(self):
        brief, intent, abc, report, sha = demo.inputs(ROOT)
        self.assertEqual(report["status"], "pair_proposed_offline")
        self.assertEqual(report["request_difference_fields"], ["abc"])
        self.assertEqual(report["candidate_abc"], abc.replace('"Dm"D8F8A16|', '"Dm"D8F8A8A8|', 1))
        self.assertEqual(report["arms"]["baseline"]["production_review"]["score_review"]["metrics"]["bars"], 32)
        self.assertEqual(report["arms"]["baseline"]["production_review"]["score_review"]["metrics"]["score_seconds"], 96)
        self.assertEqual(sha, nd.digest(nd._canonical(report)))
        self.assertEqual(demo.inputs(ROOT)[4], sha)
        self.assertFalse(report["render_authorized"])

    def test_demo_plan_only_does_not_use_private_inputs_or_execute(self):
        with patch.object(pair, "inputs", side_effect=AssertionError("private input")), \
             patch.object(nd, "execute", side_effect=AssertionError("native execution")):
            self.assertEqual(pair.launch(ROOT, "unused", arm="baseline", demo=True), 0)
            with self.assertRaisesRegex(ValueError, "approval"):
                pair.launch(ROOT, "unused", arm="baseline", demo=True, confirm=True, approved_sha="wrong")


    def test_original_failed_margin_blocks_fresh_submission_without_changing_identity(self):
        _, _, _, _, sha=demo.inputs(ROOT)
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(demo,"inputs",return_value=demo.inputs(ROOT)), \
             patch.object(nd,"execute",side_effect=AssertionError("native execution")):
            root=Path(tmp)
            with self.assertRaisesRegex(ValueError,"duration margin insufficient"):
                pair.launch(root,"unused",arm="baseline",demo=True,confirm=True,approved_sha=sha)
            self.assertFalse(list((root/"results/drafts").glob("controlled-pair-*")))
            self.assertEqual(pair.launch(root,"unused",arm="baseline",demo=True),0)
