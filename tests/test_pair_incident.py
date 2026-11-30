import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import native_draft as nd, pair_incident as pi
from yue2_music_director.artistic_pair import SCHEMA


class PairIncidentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.sha = "a"*64
        self.original = "b"*64
        self.changed = "c"*64
        self.brief = {"title":"Original", "style":"folk", "lyrics":"[Verse]\nOne two three",
                      "language":"en","seed":42,"duration_seconds":105}
        request = {**nd.request_for(self.brief),"abc":"fixture score"}
        key = nd.digest(nd._canonical(self.brief))
        req = nd.digest(nd._canonical(request))
        self.root = self.repo/"results/drafts"/("controlled-pair-"+key)
        self.arm = self.root/"baseline"
        self.draft = self.arm/"draft"
        self.rec = self.draft/"recognition"
        self.rec.mkdir(parents=True)
        values = {
            "manifest.json":{"schema":SCHEMA,"preflight_sha256":self.sha,"brief_sha256":key,
                "arms":{"baseline":{"request_sha256":req,"score_sha256":nd.digest(b"fixture score")}}},
            "baseline/approval.json":{"preflight_sha256":self.sha,"arm":"baseline",
                "baseline_listening_rationale":None,"baseline_receipt_sha256":None},
            "baseline/draft/brief.json":self.brief,
            "baseline/draft/request.json":request,
            "baseline/draft/journal_song.json":{"state":"COMPLETED","job_id":"job","song_id":"song",
                "audio_sha256":self.original,"brief_sha256":key,"request_sha256":req},
            "baseline/draft/latest-job-status.json":{"status":"completed"},
            "baseline/draft/acoustic.json":{"sha256":self.original,"duration_seconds":104.998,
                "true_peak_dbtp":-0.2,"integrated_lufs":-16.2},
            "baseline/draft/recognition/submission.json":{"state":"SUBMITTING","provider":"whisper",
                "language_requested":"en","audio_sha256":self.changed},
            "baseline/draft/recognition/receipt.json":{"state":"RESPONSE_RECEIVED",
                "audio_sha256":self.changed,"human_verified":False},
            "baseline/draft/recognition/recognition.json":{"provider":"whisper","text":"one two"}}
        for name,value in values.items():
            nd.atomic_write(self.root/name,value)
        nd.atomic_write(self.rec/"validated-response.json",{
            "schema":"validated-recognition-v1","audio_sha256":self.changed,
            "submission_sha256":nd._sha(self.rec/"submission.json"),
            "response_sha256":nd._sha(self.rec/"recognition.json")})

    def snapshot(self):
        return {str(p.relative_to(self.repo)):p.read_bytes()
                for p in self.repo.rglob("*") if p.is_file()}

    def test_changed_audio_receipt_text_only_no_mutation(self):
        before = self.snapshot()
        with patch.object(nd,"Client",side_effect=AssertionError("Studio access")), \
             patch.object(nd,"execute",side_effect=AssertionError("Native execution")):
            result=pi.inspect(self.repo,self.sha)
        self.assertEqual(result["status"],"diagnostic_only")
        self.assertEqual(result["journal_audio_sha256"],self.original)
        self.assertTrue(result["acoustic"]["matches_journal"])
        self.assertFalse(result["recognition"]["matches_journal"])
        self.assertTrue(result["recognition"]["validated_saved_response"])
        self.assertEqual(result["recognition"]["text_screen"]["deletions"],1)
        self.assertIn("recognition_journal_identity_mismatch",result["reasons"])
        self.assertIn("native_completion_not_persisted_in_report",result["reasons"])
        self.assertFalse(result["candidate_authorized"])
        self.assertFalse(result["original_waveform_equivalence_verified"])
        self.assertEqual(before,self.snapshot())
        self.assertFalse((self.arm/"completed.json").exists())

    def test_unverified_recognition_never_screened(self):
        nd.atomic_write(self.rec/"recognition.json",{"provider":"whisper","text":"changed"})
        result=pi.inspect(self.repo,self.sha)
        self.assertFalse(result["recognition"]["validated_saved_response"])
        self.assertIsNone(result["recognition"]["text_screen"])
        self.assertIn("recognition_evidence_unverified",result["reasons"])

    def test_missing_marker_and_wrong_approval(self):
        (self.rec/"validated-response.json").unlink()
        result=pi.inspect(self.repo,self.sha)
        self.assertIsNone(result["recognition"])
        self.assertIn("recognition_evidence_incomplete",result["reasons"])
        with self.assertRaisesRegex(ValueError,"one retained pair"):
            pi.inspect(self.repo,"f"*64)
        nd.atomic_write(self.arm/"approval.json",{"preflight_sha256":self.sha})
        with self.assertRaisesRegex(ValueError,"approval identity"):
            pi.inspect(self.repo,self.sha)

    def test_cli_read_only_and_reject_confirmation(self):
        argv=["native_draft","--repo",str(self.repo),"--url","unused","--inspect-pair",self.sha]
        with patch.object(nd,"Client",side_effect=AssertionError("Studio access")), \
             patch("sys.argv",argv),contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(nd.main(),0)
        self.assertEqual(json.loads(stream.getvalue())["status"],"diagnostic_only")
        with patch("sys.argv",argv+["--confirm-run"]), \
             contextlib.redirect_stderr(io.StringIO()),patch.object(pi,"inspect") as inspect:
            self.assertEqual(nd.main(),2)
            inspect.assert_not_called()


    def test_completion_evidence_survives_missing_report(self):
        journal=nd.read(self.draft/"journal_song.json")
        completion={"source":"library_song_get","status":"cut_short","cut_short":"length",
                    "engine_truncated":True,"musical_completion_verified":False}
        record={"schema":"native-completion-evidence-v1",
                **{k:journal[k] for k in ("brief_sha256","request_sha256","job_id","song_id")},
                "native_completion":completion}
        path=self.draft/"native-completion.json"
        nd.atomic_write(path,record)
        before=self.snapshot()
        result=pi.inspect(self.repo,self.sha)
        self.assertEqual(result["native_completion"],completion)
        self.assertIn("native_completion_unresolved",result["reasons"])
        self.assertNotIn("native_completion_not_persisted_in_report",result["reasons"])
        self.assertFalse(result["candidate_authorized"])
        self.assertEqual(before,self.snapshot())
        nd.atomic_write(path,{**record,"song_id":"wrong"})
        with self.assertRaisesRegex(ValueError,"native completion evidence differs"):
            pi.inspect(self.repo,self.sha)
