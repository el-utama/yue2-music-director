import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import autonomous as au, native_draft as nd, artist_run as ar
from test_cover_art import make_song, MusicProvider


class RootRecoveryTests(unittest.TestCase):
    def test_root_recovery_requires_existing_receipts_before_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with patch.object(au.TextProvider,"for_repo") as provider:
                for confirm, sha in ((False,"a"*64),(True,"bad"),(True,"a"*64)):
                    with self.assertRaises(ValueError):
                        au.launch(repo,"missing","Idea","en",90,"http://localhost:8791/mcp",
                                  confirm=confirm,approve_audio_sha=sha)
                provider.assert_not_called()

    def test_root_cli_and_launch_forward_approval_without_replaying_creative(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            root = make_song(repo,"one")
            draft = root/"production/draft"
            # The historical fixture supplies exact creative/native receipts.
            # Native approval itself is tested in test_native_draft.py.
            (draft/"artist-policy.json").write_text("{}",encoding="utf-8")
            nd.atomic_write(draft/"acoustic.json",{"sha256":"a"*64})
            sha = "b"*64"
            url = "http://127.0.0.1:8791/mcp"
            provider = MusicProvider("one")
            with patch.object(au.TextProvider,"for_repo",return_value=provider), \
                 patch.object(provider,"complete",wraps=provider.complete) as complete, \
                 patch.object(au,"produce",return_value=0) as produce, \
                 patch.object(au.sys,"argv",["autonomous","--repo",str(repo),"--url",url,
                                            "--job","one","--approve-audio-sha",sha,"--confirm-run"]):
                self.assertEqual(au.main(),0)
                self.assertEqual(produce.call_args.kwargs["approve_audio_sha"],sha)
                complete.assert_not_called()
            # A missing retained stage is never silently regenerated.
            (root/"reviewer.json").unlink()
            with patch.object(au.TextProvider,"for_repo") as provider:
                with self.assertRaises(ValueError):
                    au.launch(repo,"one","Original synthetic fixture","en",90,url,
                              confirm=True,approve_audio_sha=sha)
                provider.assert_not_called()

    def test_artist_runner_forwards_exact_hash_to_existing_native_executor(self):
        from test_duration_fit import ABC, INTENT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"production"
            brief = {"lyrics":"[Verse]\nOne two","duration_seconds":240}
            with patch.object(ar,"native_plan",return_value=(ABC,{})), \
                 patch.object(ar,"evaluate_plan",return_value={"decision":"retain"}), \
                 patch.object(nd,"execute",return_value={"status":"technical_review_required"}) as execute:
                ar.run(brief,INTENT,root,"http://localhost:8791/mcp",approve_audio_sha="b"*64)
                self.assertEqual(execute.call_args.kwargs["approve_audio_sha"],"b"*64)
