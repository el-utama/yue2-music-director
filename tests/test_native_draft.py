import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from yue2_music_director import native_draft as nd


class DraftTests(unittest.TestCase):
    def setUp(self):
        for name in ('wait_for_idle','assert_idle'):
            guard=patch.object(nd,name,return_value={})
            guard.start()
            self.addCleanup(guard.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.brief={"title":"Fixture","style":"English folk, 80 BPM.",
                    "lyrics":"[Verse 1]\nOne two","language":"en","seed":42,"duration_seconds":90}
        self.run=self.root/"run"
        self.audio=self.root/"audio.flac"
        self.audio.write_bytes(b"fixture")

    def setup_client(self,client):
        tools=["song_create","song_job_get","studio_wait","library_song_files","studio_status",
               "song_defaults","studio_capabilities","models_status","engine_options_get"]
        client.tools.return_value=[{"name":name,"inputSchema":{"properties":dict.fromkeys(nd.request_for(self.brief),{})}}
                                   for name in tools]
        job={"id":"job","status":"completed","seed":42,"lm_seed":42,"adapters":[],
             "songs":[{"id":"song"}]}
        def call(name,args):
            if name=="song_create":
                return {"job_id":"job"}
            if name=="song_job_get":
                return job
            if name=="library_song_files":
                return {"audio":str(self.audio)}
            if name in ("studio_status","song_defaults","studio_capabilities"):
                return {"fixture":True}
            raise AssertionError(name)
        client.call.side_effect=call

    def fake_capture(self,audio,out,url,*,confirm,language,expected_audio_sha=None):
        self.assertTrue(confirm)
        self.assertEqual(expected_audio_sha,nd._sha(audio))
        out.mkdir()
        nd.atomic_write(out/"submission.json",{"audio_sha256":nd._sha(audio),"provider":"whisper","language_requested":language})
        nd.atomic_write(out/"receipt.json",{"state":"RESPONSE_RECEIVED","audio_sha256":nd._sha(audio)})
        nd.atomic_write(out/"recognition.json",{"provider":"whisper","text":"one two"})

    def test_single_draft_and_cached_review(self):
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"_measure",return_value={"sha256":nd._sha(self.audio),
                  "true_peak_dbtp":-1.2,"integrated_lufs":-17,"duration_seconds":30}), \
             patch.object(nd,"capture",side_effect=self.fake_capture) as capture:
            client=factory.return_value.connect.return_value
            self.setup_client(client)
            report=nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            self.assertEqual(report["status"],"provisional_draft")
            self.assertFalse(report["automatic_acceptance"])
            self.assertEqual(report["lyric_screen"]["WER"]["edits"],0)
            self.assertEqual(nd.execute(self.brief,self.run,"unused"),report)
            self.assertEqual(sum(c.args[0]=="song_create" for c in client.call.call_args_list),1)
            capture.assert_called_once()
            factory.assert_called_once()

    def test_native_empty_adapters_are_null_in_compact_job(self):
        for adapters in (None,[]):
            nd.verify_completed_settings({"seed":42,"lm_seed":42,"adapters":adapters},self.brief)
        for job in ({"seed":42,"lm_seed":42}, {"seed":42,"lm_seed":42,"adapters":["unexpected"]},
                    {"seed":42,"lm_seed":43,"adapters":None}):
            with self.assertRaises(ValueError):
                nd.verify_completed_settings(job,self.brief)

    def test_unknown_submission_never_retries(self):
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"):
            client=factory.return_value.connect.return_value
            self.setup_client(client)
            old=client.call.side_effect
            def fail(name,args):
                if name=="song_create":
                    raise nd.MCPError("lost receipt")
                return old(name,args)
            client.call.side_effect=fail
            with self.assertRaises(nd.MCPError):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            with self.assertRaisesRegex(ValueError,"never resubmit"):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            self.assertEqual(sum(c.args[0]=="song_create" for c in client.call.call_args_list),1)

    def test_recognition_failure_never_retries(self):
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"_measure",return_value={"sha256":nd._sha(self.audio),
                  "true_peak_dbtp":0,"integrated_lufs":-17,"duration_seconds":30}), \
             patch.object(nd,"capture") as capture:
            self.setup_client(factory.return_value.connect.return_value)
            def fail(audio,out,*args,**kwargs):
                out.mkdir()
                raise nd.MCPError("recognition failed after attempt")
            capture.side_effect=fail
            with self.assertRaises(nd.MCPError):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            with self.assertRaisesRegex(ValueError,"outcome unverified"):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            capture.assert_called_once()

    def test_brief_validation_and_no_implicit_generation(self):
        path=self.root/"brief.json"
        path.write_text(json.dumps(self.brief),encoding="utf-8")
        self.assertEqual(nd.load_brief(path),self.brief)
        for field,value in (("duration_seconds",241),("seed",True),("lyrics","[Verse 1]")):
            path.write_text(json.dumps({**self.brief,field:value}),encoding="utf-8")
            with self.assertRaises(ValueError):
                nd.load_brief(path)
        self.assertEqual(nd.request_for(self.brief)["music_source"],{"kind":"local"})
        self.assertNotIn("abc",nd.request_for(self.brief))

    def test_director_demo_structure_and_signature(self):
        from yue2_music_director.music import parse_score
        folder=Path(__file__).resolve().parents[1]/"examples/director-demo"
        brief=nd.load_brief(folder/"brief.json")
        abc=(folder/"score.abc").read_text(encoding="utf-8")
        review=nd.verify_directed_score(abc,brief)
        self.assertEqual(review["actual_sung_sections"],["verse#1","chorus#1","verse#2","chorus#2"])
        self.assertAlmostEqual(review["score_seconds"],40*240/88)
        score=parse_score(abc)
        self.assertEqual(score.counts,{"Vocal":40,"Ins":40})
        pitches=[e.pitch for e in score.events if e.voice=="Vocal" and e.kind=="note"]
        self.assertEqual((min(pitches),max(pitches)),(60,71))
        # Each two-bar phrase has an intentionally designed attack count;
        # these are not inferred acoustic syllable boundaries.
        expected=[[8,7,8,8],[7,7,10,9],[8,7,9,8],[7,7,10,9]]
        for index,counts in enumerate(expected):
            for line,count in enumerate(counts):
                bars=score.bar_events["Vocal"][4+8*index+2*line:6+8*index+2*line]
                self.assertEqual(sum(e.kind=="note" for b in bars for e in b),count)
        saved={"id":"song","metadata":{"job_id":"job"},
               "generation_settings":{"abc":abc,"cot":"full","lyrics":brief["lyrics"]}}
        nd.verify_saved_directed_score(saved,abc,"song","job",brief)
        saved["generation_settings"]["abc"]=abc.replace("E2E2G4G4A4","D2E2G4G4A4",1)
        with self.assertRaisesRegex(ValueError,"differ"):
            nd.verify_saved_directed_score(saved,abc,"song","job",brief)

    def test_directed_draft_rejects_bad_score_before_connecting(self):
        with patch.object(nd,"Client") as client:
            with self.assertRaisesRegex(ValueError,"failed structural review"):
                nd.execute(self.brief,self.run,"unused",abc="invalid")
            client.assert_not_called()

    def test_directed_draft_uses_explicit_score_and_native_compatibility(self):
        abc='X:1\nT:\nM:4/4\nL:1/16\nQ:1/4=80\nV: Vocal clef=treble name="Vocal Melody" snm="Vocal"\nV: Ins clef=treble name="Ins Melody" snm="Inst."\nK:C\n% verse\nV: Vocal\n"C"C8D8|\nV: Ins\nZ|\n'
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"_measure",return_value={"sha256":nd._sha(self.audio),
                  "true_peak_dbtp":-1.2,"integrated_lufs":-17,"duration_seconds":30}), \
             patch.object(nd,"capture",side_effect=self.fake_capture), \
             patch("yue2_music_director.midi.extract_midi",return_value=b"fixture"), \
             patch("yue2_music_director.midi.midi_header",return_value={"tracks":2}), \
             patch("yue2_music_director.temporal_evidence.native_song_read",return_value={
                 "id":"song","metadata":{"job_id":"job"},
                 "generation_settings":{"abc":abc,"lyrics":self.brief["lyrics"],"cot":"full"}}):
            client=factory.return_value.connect.return_value
            self.setup_client(client)
            tools=client.tools.return_value
            for t in tools:
                if t["name"]=="song_create":
                    t["inputSchema"]["properties"]["abc"]={}
            tools.append({"name":"score_to_midi","inputSchema":{"properties":{"abc":{}}}})
            old=client.call.side_effect
            client.call.side_effect=lambda name,args: {} if name=="score_to_midi" else old(name,args)
            report=nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp",abc=abc)
            self.assertTrue(report["saved_score_verified"])
            calls=client.call.call_args_list
            self.assertLess([c.args[0] for c in calls].index("score_to_midi"),
                            [c.args[0] for c in calls].index("song_create"))
            self.assertEqual(next(c.args[1]["abc"] for c in calls if c.args[0]=="song_create"),abc)
            self.assertEqual(nd.execute(self.brief,self.run,"unused",abc=abc),report)



    def test_native_layout_rejects_old_header_and_overlong_groups(self):
        abc=(Path(__file__).resolve().parents[1]/"examples/director-demo/score.abc").read_text(encoding="utf-8")
        nd.verify_native_directed_layout(abc)
        with self.assertRaisesRegex(ValueError,"eight-line native header"):
            nd.verify_native_directed_layout(abc.replace("T:\n","T:Title\n"))
        lines=abc.splitlines()
        i=lines.index("% verse")+1
        lines[i+1]+=lines[i+5]
        lines[i+3]+=lines[i+7]
        del lines[i+4:i+8]
        old="\n".join(lines)+"\n"
        self.assertEqual(nd.score_signature(abc),nd.score_signature(old))
        with self.assertRaisesRegex(ValueError,"1–4 equal bars"):
            nd.verify_native_directed_layout(old)

    def test_native_rejection_explains_problem(self):
        from yue2_music_director.midi import extract_midi
        for raw in ({"structuredContent":{"ok":False,"error":"Expected native X:1 and blank T: header"}},
                    {"content":[{"type":"text","text":json.dumps({"ok":False,"error":"Expected native X:1 and blank T: header"})}]}):
            with self.assertRaisesRegex(ValueError,"Studio rejected score: Expected native X:1"):
                extract_midi(raw)

    def test_native_lyrics_only_permits_documented_line_endings(self):
        raw="[Verse 1]\r\nOne  two\r\n\r\nThree\n"
        lf=raw.replace("\r\n","\n")
        brief={**self.brief,"lyrics":raw}
        self.assertEqual(nd.request_for(brief)["lyrics"],raw)
        self.assertTrue(nd.native_lyrics_match(raw,raw))
        self.assertTrue(nd.native_lyrics_match(raw,lf))
        for changed in (lf.strip(),lf.replace("  "," "),lf.replace("Three","Four"),
                        lf.replace("\n","\r"),lf.replace("\n\n","\n"),None,True):
            with self.subTest(changed=changed):
                self.assertFalse(nd.native_lyrics_match(raw,changed))
        self.assertFalse(nd.native_lyrics_match(lf,raw))
        self.assertFalse(nd.native_lyrics_match("A\rB","A\nB"))
        self.assertEqual(brief["lyrics"],raw)

    def test_directed_score_verifies_native_normalized_operator_lyrics(self):
        abc=(Path(__file__).resolve().parents[1]/"examples/director-demo/score.abc").read_text(encoding="utf-8")
        brief=nd.load_brief(Path(__file__).resolve().parents[1]/"examples/director-demo/brief.json")
        expected=brief["lyrics"].replace("\r\n","\n")
        brief["lyrics"]=expected.replace("\n","\r\n")
        saved={"id":"song","metadata":{"job_id":"job"},
               "generation_settings":{"abc":abc,"cot":"full","lyrics":expected}}
        for native in (False,True):
            nd.verify_saved_directed_score(saved,abc,"song","job",brief,native=native)
        saved["generation_settings"]["lyrics"]=expected+" "
        with self.assertRaisesRegex(ValueError,"differ"):
            nd.verify_saved_directed_score(saved,abc,"song","job",brief)


    def test_approved_recovery_of_completed_audio_without_replay(self):
        from test_duration_fit import ABC, INTENT
        brief={**self.brief,"lyrics":"[Verse]\nOne two","duration_seconds":240}
        intent=INTENT
        url="http://127.0.0.1:8791/mcp"
        old_sha=nd._sha(self.audio)
        def measure(audio,*_):
            # Simulate a native library file change after the journal is saved.
            audio.write_bytes(b"updated fixture")
            return {"sha256":nd._sha(audio),"true_peak_dbtp":-1.2,
                    "integrated_lufs":-17,"duration_seconds":207.8}
        saved={"id":"song","metadata":{"job_id":"job"},
               "generation_settings":{"abc":ABC,"lyrics":brief["lyrics"],"cot":"full"}}
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"_measure",side_effect=measure) as acoustic, \
             patch.object(nd,"capture",side_effect=self.fake_capture) as capture, \
             patch("yue2_music_director.midi.extract_midi",return_value=b"fixture"), \
             patch("yue2_music_director.midi.midi_header",return_value={"tracks":2}), \
             patch("yue2_music_director.temporal_evidence.native_song_read",return_value=saved):
            client=factory.return_value.connect.return_value
            self.setup_client(client)
            client.tools.return_value.append({"name":"score_to_midi","inputSchema":{"properties":{"abc":{}}}})
            for tool in client.tools.return_value:
                if tool["name"]=="song_create":
                    tool["inputSchema"]["properties"]["abc"]={}
            call=client.call.side_effect
            client.call.side_effect=lambda name,args: {} if name=="score_to_midi" else call(name,args)
            args=(brief,self.run,url)
            kwargs={"abc":ABC,"artist":intent,"expected_configuration":{}}
            with self.assertRaisesRegex(ValueError,"Acoustic evidence identity differs"):
                nd.execute(*args,**kwargs)
            journal=(self.run/"journal_song.json").read_bytes()
            self.assertEqual(nd.read(self.run/"journal_song.json")["audio_sha256"],old_sha)
            new_sha=nd._sha(self.audio)
            capture.assert_not_called()
            for approval in (None,"f"*64):
                with self.assertRaises(ValueError):
                    nd.execute(*args,**kwargs,approve_audio_sha=approval)
            self.assertFalse((self.run/"audio-identity-recovery.json").exists())
            report=nd.execute(*args,**kwargs,approve_audio_sha=new_sha)
            self.assertEqual(report["audio_sha256"],new_sha)
            self.assertEqual(report["status"],"technical_review_required")
            self.assertFalse(report["audio_identity_recovery"]["original_waveform_equivalence_verified"])
            self.assertEqual((self.run/"journal_song.json").read_bytes(),journal)
            self.assertEqual(nd.execute(*args,**kwargs),report)
            self.assertEqual(sum(c.args[0]=="song_create" for c in client.call.call_args_list),1)
            acoustic.assert_called_once()
            capture.assert_called_once()
            self.audio.write_bytes(b"third version")
            with self.assertRaises(ValueError):
                nd.execute(*args,**kwargs,approve_audio_sha=nd._sha(self.audio))

    def test_audio_approval_without_completed_draft_never_connects(self):
        with patch.object(nd,"Client") as client:
            with self.assertRaisesRegex(ValueError,"existing completed"):
                nd.execute(self.brief,self.run,"unused",approve_audio_sha="a"*64)
            client.assert_not_called()


    def test_post_import_changes_before_frozen_identity(self):
        def idle(client,stage):
            if stage=="completed song audio identity":
                self.audio.write_bytes(b"finalized cover metadata")
            return {}
        def measure(audio,*args):
            return {"sha256":nd._sha(audio),"true_peak_dbtp":-1.2,
                    "integrated_lufs":-17,"duration_seconds":30}
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"wait_for_idle",side_effect=idle),patch.object(nd,"_measure",side_effect=measure), \
             patch.object(nd,"capture",side_effect=self.fake_capture) as capture:
            self.setup_client(factory.return_value.connect.return_value)
            report=nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            self.assertEqual(report["audio_sha256"],nd._sha(self.audio))
            self.assertEqual(nd.read(self.run/"journal_song.json")["audio_sha256"],report["audio_sha256"])
            capture.assert_called_once()

    def test_late_audio_change_after_acoustic_blocks_asr_and_resume(self):
        def idle(client,stage):
            if stage=="local lyric recognition":
                self.audio.write_bytes(b"late native rewrite")
            return {}
        with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value={}), \
             patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
             patch.object(nd,"wait_for_idle",side_effect=idle), \
             patch.object(nd,"_measure",return_value={"sha256":nd._sha(self.audio),
                 "true_peak_dbtp":-1.2,"integrated_lufs":-17,"duration_seconds":30}), \
             patch.object(nd,"capture") as capture:
            client=factory.return_value.connect.return_value
            self.setup_client(client)
            with self.assertRaisesRegex(ValueError,"changed before recognition"):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            journal=(self.run/"journal_song.json").read_bytes()
            with self.assertRaisesRegex(ValueError,"Completed audio identity changed"):
                nd.execute(self.brief,self.run,"http://127.0.0.1:8791/mcp")
            self.assertEqual((self.run/"journal_song.json").read_bytes(),journal)
            capture.assert_not_called()
            self.assertEqual(sum(c.args[0]=="song_create" for c in client.call.call_args_list),1)
