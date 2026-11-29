import tempfile
import unittest
from pathlib import Path
from yue2_music_director import autonomous as au, native_draft as nd


class FinalReviewIntegrityTests(unittest.TestCase):
    def test_draft_status_propagates_and_legacy_receipt_stays_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ("brief.json","production/draft/report.json",
                         "production/neutral-listening/review-packet.json"):
                path=root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text("{}",encoding="utf-8")
            row={"audio":"fixture.flac","audio_sha256":"a"*64}
            decision={"decision":"retain_provisional","rationale":"Review","suggested_next_step":"Listen"}
            report={"song_id":"fixture","status":"provisional_draft",
                    "headroom_pass":True,"duration_cap_screen_pass":True}
            self.assertEqual(au.finalize_result(root,report,row,decision),0)
            path=root/"result.json"
            original=path.read_bytes()
            self.assertEqual(nd.read(path)["status"],"provisional")
            recovered={**report,"status":"technical_review_required",
                       "audio_identity_recovery":{"original_waveform_equivalence_verified":False}}
            self.assertEqual(au.finalize_result(root,recovered,row,decision),0)
            self.assertEqual(path.read_bytes(),original)
            path.unlink()
            self.assertEqual(au.finalize_result(root,recovered,row,decision),0)
            result=nd.read(path)
            self.assertEqual(result["status"],"review_required")
            self.assertIn("audio_identity_recovery_waveform_equivalence_unverified",result["technical_review_reasons"])
            self.assertFalse(result["automatic_acceptance"])
            self.assertEqual(result["human_listening_verdict"],"pending")
            self.assertEqual(au.finalize_result(root,recovered,row,decision),0)
            self.assertEqual(nd.read(path),result)
