import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import artistic_pair as pair, artistic_preflight as ap, native_draft as nd
from yue2_music_director.phonetic_lyrics import load
from test_artistic_preflight import BRIEF, INTENT
from test_intent_revision import plan
from test_lyric_fit import ABC, DICT


class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.preflight = ap.prepare(BRIEF, INTENT, ABC, plan(), load(DICT))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.root = self.repo/"results/drafts"/("controlled-pair-"+self.preflight["brief_sha256"])
        self.sha = "a"*64
        self.enterContext(patch.object(pair, "inputs", return_value=(BRIEF, INTENT, ABC, self.preflight, self.sha)))
        self.config = {"profile": "fixture"}
        self.calls = []

    def execute(self, brief, draft, url, *, abc, artist, expected_configuration):
        self.calls.append((draft, expected_configuration))
        draft.mkdir(parents=True)
        arm = draft.parent.name
        expected = self.preflight["arms"][arm]
        audio = draft.parent/"song.flac"
        audio.write_bytes(arm.encode())
        sha = nd._sha(audio)
        request = {**nd.request_for(brief), "abc": abc}
        identity = {"job_id": arm+"-job", "song_id": arm+"-song", "audio_sha256": sha,
                    "request_sha256": expected["request_sha256"],
                    "brief_sha256": self.preflight["brief_sha256"]}
        pre = {"score_sha256": expected["score_sha256"],
               "structural_review": expected["production_review"], "midi": {"fixture": True}}
        post = {"score_sha256": expected["score_sha256"]}
        acoustic = {"sha256": sha, "duration_seconds": 3}
        report = {**identity, "schema": "native-draft-v1", "generation_path": "explicit_score",
                  "artistic_intent": artist, "automatic_acceptance": False,
                  "saved_score_verified": True, "actual_lyric_conditioning_verified": True,
                  "score_review": pre, "saved_score_review": post, "audio": str(audio),
                  "acoustic": acoustic, "headroom_pass": True, "duration_cap_screen_pass": True,
                  "native_completion": {"status": "not_flagged"}, "lyric_screen": {}}
        values = {"brief.json": brief, "request.json": request,
                  "artist-policy.json": {"intent": artist, "planner_configuration": expected_configuration},
                  "journal_song.json": {**identity, "state": "COMPLETED",
                                        "reference_configuration": self.config},
                  "submission-response.json": {}, "score-review.json": pre,
                  "saved-score-review.json": post, "report.json": report, "acoustic.json": acoustic,
                  "recognition/receipt.json": {"state": "RESPONSE_RECEIVED", "audio_sha256": sha},
                  "recognition/submission.json": {"audio_sha256": sha, "provider": "whisper",
                                                   "language_requested": brief["language"]},
                  "recognition/recognition.json": {}}
        (draft/"recognition").mkdir()
        for name, value in values.items():
            nd.atomic_write(draft/name, value)
        (draft/"saved-score.abc").write_bytes(abc.encode())
        return report

    def run_arm(self, arm, reason=None, **kw):
        return pair.launch(self.repo, "unused", arm=arm, confirm=True,
                           approved_sha=self.sha, reason=reason, **kw)

    def test_plan_only_and_approval_gate(self):
        with patch.object(nd, "execute", side_effect=AssertionError("unexpected execution")):
            self.assertEqual(pair.launch(self.repo, "unused", arm="baseline"), 0)
            self.assertFalse(self.root.exists())
            with self.assertRaisesRegex(ValueError, "approval"):
                pair.launch(self.repo, "unused", arm="baseline", confirm=True, approved_sha="wrong")
            with self.assertRaisesRegex(ValueError, "baseline first"):
                self.run_arm("candidate", "Fixture reason")
            with self.assertRaisesRegex(ValueError, "rationale"):
                self.run_arm("candidate")
            self.assertFalse(self.root.exists())

    def test_sequential_and_resume(self):
        with patch.object(nd, "execute", side_effect=self.execute):
            self.run_arm("baseline")
            self.run_arm("baseline")
            self.run_arm("candidate", "Fixture reason")
            self.run_arm("candidate", "Fixture reason")
            self.assertEqual(len(self.calls), 2)
            self.assertIsNone(self.calls[0][1])
            self.assertEqual(self.calls[1][1], self.config)
            self.assertNotEqual(self.calls[0][0], self.calls[1][0])
            with self.assertRaisesRegex(ValueError, "Frozen pair"):
                self.run_arm("candidate", "Changed reason")

    def test_changed_baseline_and_configuration(self):
        with patch.object(nd, "execute", side_effect=self.execute):
            self.run_arm("baseline")
            audio = self.root/"baseline/song.flac"
            old = audio.read_bytes()
            audio.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "audio or recognition"):
                self.run_arm("candidate", "Fixture reason")
            self.assertEqual(len(self.calls), 1)
            audio.write_bytes(old)
            self.config = {"profile": "changed"}
            with self.assertRaisesRegex(ValueError, "configuration differs"):
                self.run_arm("candidate", "Fixture reason")
            self.assertFalse((self.root/"candidate/completed.json").exists())

    def test_failed_baseline_never_starts_candidate(self):
        with patch.object(nd, "execute", side_effect=ValueError("Ambiguous native submission")) as execute:
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                self.run_arm("baseline")
            with self.assertRaisesRegex(ValueError, "baseline first"):
                self.run_arm("candidate", "Fixture reason")
            self.assertEqual(execute.call_count, 1)
            self.assertFalse((self.root/"candidate").exists())

    def test_other_draft_and_lock_refused(self):
        existing = self.root.parent/("artist-"+self.preflight["brief_sha256"])
        existing.mkdir(parents=True)
        with patch.object(nd, "execute", side_effect=AssertionError("unexpected execution")):
            with self.assertRaisesRegex(ValueError, "Brief already used"):
                self.run_arm("baseline")
            existing.rmdir()
            (self.root.parent/".active").write_text("existing owner")
            with self.assertRaises(FileExistsError):
                self.run_arm("baseline")
