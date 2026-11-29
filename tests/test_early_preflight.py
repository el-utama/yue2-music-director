import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_autonomous import Provider
from yue2_music_director import autonomous as au, readiness as rd
from yue2_music_director.lock_status import LOCKS

URL="http://127.0.0.1:8791/mcp"


class EarlyPreflightTests(unittest.TestCase):
    def test_preview_and_failed_new_job_spend_no_hosted_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            provider=Provider(stop=True)
            args=(repo,"one","Idea","en",90,URL)
            with patch.object(rd,"native_preflight",side_effect=ValueError("private local detail")) as check, \
                 patch.object(au.TextProvider,"for_repo",return_value=provider) as factory, \
                 patch.object(au.artist_run,"run") as native:
                self.assertEqual(au.launch(*args),0)
                check.assert_not_called()
                with self.assertRaisesRegex(ValueError,"before hosted work"):
                    au.launch(*args,confirm=True)
                self.assertEqual(provider.calls,[])
                factory.assert_not_called()
                native.assert_not_called()
                check.assert_called_once_with(URL)
                self.assertFalse((repo/"results/autonomous/one").exists())

    def test_new_job_checks_once_and_existing_job_resumes_without_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            provider=Provider(stop=True)
            args=(repo,"one","Idea","en",90,URL)
            def check(url):
                self.assertEqual(url,URL)
                self.assertEqual(provider.calls,[])
            with patch.object(rd,"native_preflight",side_effect=check) as preflight:
                self.assertEqual(au.launch(*args,confirm=True,provider_factory=lambda:provider),2)
                preflight.side_effect=AssertionError("retained job must not run early preflight")
                self.assertEqual(au.launch(*args,confirm=True,provider_factory=lambda:provider),2)
                preflight.assert_called_once()
            self.assertEqual(provider.calls,["composer","lyricist","reviewer"])

    def test_other_lock_blocks_before_native_or_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            lock=repo/LOCKS["drafts"]
            lock.parent.mkdir(parents=True)
            lock.write_text("retained",encoding="utf-8")
            with patch.object(rd,"native_preflight") as check, \
                 patch.object(au.TextProvider,"for_repo") as factory:
                with self.assertRaisesRegex(ValueError,"production lock"):
                    au.launch(repo,"one","Idea","en",90,URL,confirm=True)
                check.assert_not_called()
                factory.assert_not_called()
            self.assertEqual(lock.read_text(encoding="utf-8"),"retained")

    def test_shared_helper_uses_read_only_fixture_and_never_waits(self):
        with patch.object(rd.shutil,"which",return_value="fixture"), \
             patch.object(rd,"Client") as factory, \
             patch.object(rd.artist_run,"_preflight") as check:
            rd.native_preflight(URL)
            factory.assert_called_once_with(URL,timeout=10)
            self.assertEqual(check.call_args.args[1],rd.BRIEF)
            self.assertFalse(check.call_args.kwargs["wait"])
            self.assertTrue(check.call_args.args[2]["harmony"]["follow_lyrics"])
