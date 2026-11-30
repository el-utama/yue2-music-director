import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from yue2_music_director.native_recognition import capture, review, BUSY_KEYS, _busy_keys


def response(text):
    return {"provider":"whisper","text":text}


class NativeRecognitionTests(unittest.TestCase):
    def test_review_localizes_and_preserves_counts(self):
        report = review("[Verse]\none two\nthree four\n[Chorus]\nfive six",
                        response("one extra two three four five six"),
                        response("one two three wrong five six"))
        self.assertEqual(report["arms"]["A"]["insertions"],1)
        self.assertEqual(report["reference_lines"][0]["A_count"],1)
        self.assertEqual(report["reference_lines"][1]["B_count"],1)
        self.assertFalse(report["human_verified"])
        self.assertEqual(report["quality_decision"],"human_review_required")
        self.assertEqual(report["recognition_calls"],0)

    def test_boundary_insertions_not_assigned(self):
        report = review("[Verse]\none two\nthree four",
                        response("one two extra three four"),response("one two three four"))
        self.assertEqual(len(report["boundary_insertions"]["A"]),1)
        self.assertEqual(sum(x["A_count"] for x in report["reference_lines"]),0)
        self.assertEqual(report["boundary_insertions"]["A"][0]["preceding_line"]["line_index"],1)

    def test_invalid_response(self):
        for bad in ({}, {"provider":"openrouter","text":"one"},response(" ")):
            with self.assertRaises(ValueError):
                review("[Verse]\none",bad,response("one"))

    def test_capture_guards_and_no_retry(self):
        with TemporaryDirectory() as d:
            audio=Path(d)/"a.flac"
            audio.write_bytes(b"synthetic fixture")
            out=Path(d)/"result"
            with self.assertRaises(ValueError):
                capture(audio,out)
            c=MagicMock()
            c.tools.return_value=[{"name":x} for x in
                ("karaoke_settings_get","studio_status","lyrics_recognise")]
            settings={"provider":"whisper","enabled":True,"ready":True,"download":None,
                      "models":[{"id":"crisperwhisper-turbo","installed":True}]}
            status={k:None for k in BUSY_KEYS}
            with patch("yue2_music_director.native_recognition.Client") as factory:
                factory.return_value.connect.return_value=c
                c.call.side_effect=[{"structuredContent":{**settings,"provider":"openrouter"}}]
                with self.assertRaises(ValueError):
                    capture(audio,out,"http://localhost:1234/mcp",confirm=True)
                self.assertFalse(out.exists())
                c.call.side_effect=[{"structuredContent":settings},{"structuredContent":status},
                                    TimeoutError("unknown outcome")]
                with self.assertRaises(TimeoutError):
                    capture(audio,out,"http://localhost:1234/mcp",confirm=True)
                self.assertTrue((out/"submission.json").exists())
                self.assertFalse((out/"receipt.json").exists())
                count=c.call.call_count
                with self.assertRaises(ValueError):
                    capture(audio,out,"http://localhost:1234/mcp",confirm=True)
                self.assertEqual(c.call.call_count,count)

    def test_terminal_stem_record_is_not_active(self):
        status = {k:None for k in BUSY_KEYS}
        terminal = {"song_id":"synthetic-id","done":True,"error":None,"progress":1.0}
        status["stems"] = terminal
        self.assertEqual(_busy_keys(status), [])
        for change in ({"done":False},{"error":"failure"},{"progress":0.5},
                       {"progress":True},{"song_id":""}):
            self.assertEqual(_busy_keys({**status,"stems":{**terminal,**change}}),["stems"])
        self.assertEqual(_busy_keys({**status,"processing":{"done":True}}),["processing"])
        self.assertEqual(_busy_keys({**status,"song_jobs":[{"id":"active"}]}),["song_jobs"])
        self.assertEqual(_busy_keys({**status,"stems":{}}),["stems"])
        self.assertEqual(_busy_keys({**status,"stems":{"done":True}}),["stems"])
        with self.assertRaises(ValueError):
            _busy_keys({})

    def test_success_keeps_raw_response(self):
        with TemporaryDirectory() as d:
            audio=Path(d)/"a.wav"
            audio.write_bytes(b"fixture")
            out=Path(d)/"result"
            c=MagicMock()
            c.tools.return_value=[{"name":x} for x in
                ("karaoke_settings_get","studio_status","lyrics_recognise")]
            settings={"provider":"whisper","enabled":True,"ready":True,"download":None,
                      "models":[{"id":"crisperwhisper-turbo","installed":True}]}
            raw=response("one two")
            c.call.side_effect=[{"structuredContent":settings},
                                {"structuredContent":{**{k:None for k in BUSY_KEYS},
                                    "stems":{"song_id":"synthetic-id","done":True,
                                             "error":None,"progress":1.0}}},
                                {"structuredContent":raw}]
            with patch("yue2_music_director.native_recognition.Client") as factory:
                factory.return_value.connect.return_value=c
                result=capture(audio,out,"http://localhost:1234/mcp",confirm=True)
            self.assertEqual(result["recognition_calls"],1)
            self.assertEqual(json.loads((out/"recognition.json").read_text()),raw)
            self.assertTrue((out/"receipt.json").exists())

    def test_validated_response_recovers_without_new_call(self):
        from yue2_music_director import native_recognition as nr, experiments
        with TemporaryDirectory() as d:
            audio = Path(d)/"a.flac"
            audio.write_bytes(b"fixture")
            out = Path(d)/"result"
            c = MagicMock()
            c.tools.return_value = [{"name":x} for x in
                ("karaoke_settings_get","studio_status","lyrics_recognise")]
            settings = {"provider":"whisper","enabled":True,"ready":True,"download":None,
                        "models":[{"id":"crisperwhisper-turbo","installed":True}]}
            c.call.side_effect = [{"structuredContent":settings},
                                  {"structuredContent":{k:None for k in BUSY_KEYS}},
                                  {"structuredContent":response("one two")}]
            write = experiments._write
            def interrupt(path, data):
                if path.name == "receipt.json":
                    raise OSError("injected interruption")
                return write(path, data)
            with patch.object(nr, "Client") as factory, patch.object(experiments, "_write", side_effect=interrupt):
                factory.return_value.connect.return_value = c
                with self.assertRaisesRegex(OSError, "injected"):
                    nr.capture(audio,out,"http://localhost:1234/mcp",confirm=True,language="en")
            self.assertTrue((out/"validated-response.json").exists())
            self.assertFalse((out/"receipt.json").exists())
            count = c.call.call_count
            with patch.object(nr, "Client") as factory:
                with self.assertRaises(ValueError):
                    nr.recover_receipt(audio,out,"id")
                raw = (out/"recognition.json").read_bytes()
                (out/"recognition.json").write_text('{"provider":"whisper","text":"different"}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    nr.recover_receipt(audio,out,"en")
                (out/"recognition.json").write_bytes(raw)
                original = audio.read_bytes()
                audio.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    nr.recover_receipt(audio,out,"en")
                audio.write_bytes(original)
                nr.recover_receipt(audio,out,"en")
                nr.recover_receipt(audio,out,"en")
                factory.assert_not_called()
            self.assertEqual(c.call.call_count,count)
            self.assertEqual(json.loads((out/"receipt.json").read_text())["audio_sha256"],nr._sha(audio))

    def test_raw_response_alone_is_not_recoverable(self):
        from yue2_music_director import native_recognition as nr
        with TemporaryDirectory() as d:
            audio = Path(d)/"a.wav"
            audio.write_bytes(b"fixture")
            out = Path(d)/"result"
            out.mkdir()
            nr._write(out/"recognition.json",response("one two"))
            with self.assertRaisesRegex(ValueError,"unverified"):
                nr.recover_receipt(audio,out,"en")
            self.assertFalse((out/"receipt.json").exists())

    def test_only_matching_finished_preview_exempted(self):
        run={"id":"r","song_id":"s","done":True,"preview_ready":True,"error":None}
        status={**{k:None for k in BUSY_KEYS},"processing":run}
        self.assertEqual(_busy_keys(status),["processing"])
        self.assertEqual(_busy_keys(status,run),[])
        self.assertEqual(_busy_keys({**status,"midi":{"done":False}},run),["midi"])
        for change in ({"id":"other"},{"done":False},{"preview_ready":False},{"error":"failed"}):
            with self.assertRaises(ValueError):
                _busy_keys({**status,"processing":{**run,**change}},run)
        with self.assertRaises(ValueError):
            _busy_keys({**status,"processing":None},run)


    def test_frozen_audio_identity_before_native_recognition(self):
        from yue2_music_director import native_recognition as nr
        with TemporaryDirectory() as d:
            audio=Path(d)/"a.flac"
            audio.write_bytes(b"fixture")
            out=Path(d)/"result"
            sha=nr._sha(audio)
            with patch.object(nr,"Client") as factory:
                with self.assertRaisesRegex(ValueError,"identity differs"):
                    nr.capture(audio,out,"http://localhost:1234/mcp",confirm=True,
                               expected_audio_sha="a"*64)
                factory.assert_not_called()
                c=factory.return_value.connect.return_value
                c.tools.return_value=[{"name":x} for x in
                    ("karaoke_settings_get","studio_status","lyrics_recognise")]
                settings={"provider":"whisper","enabled":True,"ready":True,"download":None,
                          "models":[{"id":"crisperwhisper-turbo","installed":True}]}
                def call(name,args):
                    if name=="karaoke_settings_get":
                        return {"structuredContent":settings}
                    if name=="studio_status":
                        audio.write_bytes(b"changed during readiness")
                        return {"structuredContent":{k:None for k in BUSY_KEYS}}
                    raise AssertionError("Unexpected recognition call")
                c.call.side_effect=call
                with self.assertRaisesRegex(ValueError,"changed during recognition readiness"):
                    nr.capture(audio,out,"http://localhost:1234/mcp",confirm=True,
                               expected_audio_sha=sha)
                self.assertFalse(out.exists())
                self.assertEqual([x.args[0] for x in c.call.call_args_list],
                                 ["karaoke_settings_get","studio_status"])
