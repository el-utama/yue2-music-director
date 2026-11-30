import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import artist_run as ar, native_draft as nd

ABC=('X:1\nT:\nM:2/4\nL:1/32\nQ:1/4=60\n'
     'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
     'V: Ins clef=treble name="Ins Melody" snm="Inst."\nK:Dm\n'
     '% verse\nV: Vocal\n"Dm"D8F8|\nV: Ins\nZ|\n')
BRIEF={"title":"Fixture","style":"Blues","lyrics":"[Verse]\nOne two",
       "language":"en","seed":42,"duration_seconds":90}
URL="http://127.0.0.1:8791/mcp"


def intent(route="auto",constraints=None,flags=None):
    constraints=constraints or {}
    reviewed=route=="reviewed_native" or (route=="auto" and any(c["mode"]=="must" for c in constraints.values()))
    return {"schema":ar.SCHEMA,"route":route,"concept":"An original song",
            "emotional_arc":"A rise and resolution","performance":"Sparse and warm",
            "section_purposes":{"verse#1":"Tell a story"},"constraints":constraints,
            "retain_soft_flags":flags or {},"follow_lyrics":False,
            "budget":{"score_jobs":int(reviewed),"song_jobs":1,"recognition_calls":1}}


class ArtistTests(unittest.TestCase):
    def setUp(self):
        guard=patch.object(ar,'assert_idle',return_value={})
        guard.start()
        self.addCleanup(guard.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_routes_and_budget(self):
        self.assertEqual(ar.route_for(ar.validate_intent(intent())),"direct_native")
        required=intent(constraints={"key":{"mode":"must","value":"Dm"}})
        self.assertEqual(ar.route_for(ar.validate_intent(required)),"reviewed_native")
        self.assertEqual(ar.route_for(ar.validate_intent(intent("explicit_score"))),"explicit_score")
        required["budget"]["score_jobs"]=0
        with self.assertRaises(ValueError):
            ar.validate_intent(required)

    def test_review_policy(self):
        preferred={"key":{"mode":"prefer","value":"Am"}}
        self.assertEqual(ar.evaluate_plan(ABC,BRIEF,intent("reviewed_native",preferred))["decision"],"stop")
        allowed=intent("reviewed_native",preferred,{"constraint_mismatch":"Creative freedom"})
        self.assertEqual(ar.evaluate_plan(ABC,BRIEF,allowed)["decision"],"retain")
        allowed["constraints"]["key"]["mode"]="must"
        self.assertEqual(ar.evaluate_plan(ABC,BRIEF,allowed)["decision"],"stop")
        self.assertEqual(ar.evaluate_plan("invalid",BRIEF,allowed)["decision"],"stop")

    def test_offline_demo_and_no_mutation(self):
        repo=Path(__file__).resolve().parents[1]
        with patch.object(ar,"Client") as client,patch.object(nd,"execute") as execute:
            self.assertEqual(ar.launch(repo,URL,confirm=False,demo=True),0)
            client.assert_not_called()
            execute.assert_not_called()

    def test_direct_route_and_immutable_identity(self):
        with patch.object(nd,"execute",return_value={"status":"provisional_draft"}) as execute, \
             patch.object(ar,"native_plan") as planner:
            root=self.root/"run"
            ar.run(BRIEF,intent(),root,URL)
            planner.assert_not_called()
            self.assertIsNone(execute.call_args.kwargs["abc"])
            with self.assertRaisesRegex(ValueError,"Retained artistic run differs"):
                ar.run(BRIEF,intent("reviewed_native"),root,URL)
            execute.assert_called_once()

    def test_reviewed_route_and_block_before_song(self):
        preferred={"key":{"mode":"prefer","value":"Am"}}
        with patch.object(ar,"native_plan",return_value=(ABC,{"profile":"same"})), \
             patch.object(nd,"execute",return_value={"status":"provisional_draft"}) as execute:
            blocked=ar.run(BRIEF,intent("reviewed_native",preferred),self.root/"blocked",URL)
            self.assertEqual(blocked["status"],"artistic_plan_stopped")
            execute.assert_not_called()
            approved=intent("reviewed_native",preferred,{"constraint_mismatch":"Creative freedom"})
            ar.run(BRIEF,approved,self.root/"retained",URL)
            self.assertEqual(execute.call_args.kwargs["abc"],ABC)
            self.assertEqual(execute.call_args.kwargs["expected_configuration"],{"profile":"same"})

    def test_plan_journal_resume_and_no_duplicate(self):
        result={"id":"plan","status":"done","lm_seed":42,"abc":ABC,
                "plans":[{"lm_seed":42,"abc":ABC}]}
        with patch.object(ar,"Client") as client_factory,patch.object(ar,"_preflight",return_value={"profile":"same"}):
            client=client_factory.return_value.connect.return_value
            client.call.side_effect=lambda name,args: {"id":"plan","status":"running"} if name=="score_compose" else result
            root=self.root
            self.assertEqual(ar.native_plan(BRIEF,intent("reviewed_native"),root,URL),(ABC,{"profile":"same"}))
            self.assertEqual(ar.native_plan(BRIEF,intent("reviewed_native"),root,URL),(ABC,{"profile":"same"}))
            self.assertEqual(sum(c.args[0]=="score_compose" for c in client.call.call_args_list),1)
            (root/"native-plan.abc").write_text("altered",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"file differs"):
                ar.native_plan(BRIEF,intent("reviewed_native"),root,URL)

    def test_plan_recovers_saved_receipt_without_resubmitting(self):
        result={"id":"plan","status":"done","lm_seed":42,"abc":ABC,
                "plans":[{"lm_seed":42,"abc":ABC}]}
        receipt={"id":"plan","status":"running"}
        journal_path=self.root/"journal_plan.json"
        receipt_path=self.root/"plan-receipt.json"
        write=nd.atomic_write

        def interrupt(path,value):
            if path==journal_path and value["state"]=="SUBMITTED":
                raise OSError("interrupted after receipt")
            write(path,value)

        chosen=intent("reviewed_native")
        with patch.object(ar,"Client") as factory,patch.object(ar,"_preflight",return_value={}):
            client=factory.return_value.connect.return_value
            client.call.side_effect=[receipt,result]
            with patch.object(nd,"atomic_write",side_effect=interrupt):
                with self.assertRaisesRegex(OSError,"interrupted after receipt"):
                    ar.native_plan(BRIEF,chosen,self.root,URL)
            self.assertEqual(nd.read(journal_path)["state"],"SUBMISSION_ATTEMPTED")
            self.assertEqual(nd.read(receipt_path),receipt)
            self.assertEqual(ar.native_plan(BRIEF,chosen,self.root,URL),(ABC,{}))
            self.assertEqual([call.args[0] for call in client.call.call_args_list],
                             ["score_compose","score_job_get"])
            self.assertEqual(client.call.call_args.args[1],{"job_id":"plan"})
            self.assertEqual(nd.read(journal_path)["state"],"COMPLETED")

    def test_ambiguous_plan_never_resubmitted(self):
        with patch.object(ar,"Client") as factory,patch.object(ar,"_preflight",return_value={}):
            client=factory.return_value.connect.return_value
            client.call.side_effect=nd.MCPError("lost receipt")
            with self.assertRaises(nd.MCPError):
                ar.native_plan(BRIEF,intent("reviewed_native"),self.root,URL)
            with self.assertRaisesRegex(ValueError,"never resubmit"):
                ar.native_plan(BRIEF,intent("reviewed_native"),self.root,URL)
            client.call.assert_called_once()


class IntegratedDraftTests(unittest.TestCase):
    def setUp(self):
        for name in ('wait_for_idle','assert_idle'):
            guard=patch.object(nd,name,return_value={})
            guard.start()
            self.addCleanup(guard.stop)

    def test_native_reviewed_minor_song_and_recognition_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            audio=root/"audio.flac"; audio.write_bytes(b"fixture")
            config={"profile":"same"}
            run=root/"draft"
            with patch.object(nd,"Client") as factory,patch.object(nd,"reference_configuration",return_value=config), \
                 patch.object(nd,"recognition_preflight"),patch.object(nd.shutil,"which",return_value="fixture"), \
                 patch.object(nd,"_measure",return_value={"sha256":nd._sha(audio),"true_peak_dbtp":-1.2,
                         "integrated_lufs":-17,"duration_seconds":30}), \
                 patch.object(nd,"capture") as capture, \
                 patch("yue2_music_director.midi.extract_midi",return_value=b"fixture"), \
                 patch("yue2_music_director.midi.midi_header",return_value={"tracks":2}), \
                 patch("yue2_music_director.temporal_evidence.native_song_read",return_value={
                     "id":"song","metadata":{"job_id":"job"},"generation_settings":{
                         "abc":ABC,"lyrics":BRIEF["lyrics"],"cot":"full","cfg_scale":-1,
                         "lyric_schedule":{"mode":"bias","bias":-4,"sections":[
                             {"start_sec":0,"lyric":[0,len(BRIEF["lyrics"])]}]}},
                     "replay_request":{"semantic_tokens":"1,2,3"}}):
                client=factory.return_value.connect.return_value
                names=["song_create","song_job_get","studio_wait","library_song_files","studio_status",
                       "song_defaults","studio_capabilities","models_status","engine_options_get","score_to_midi"]
                client.tools.return_value=[{"name":name,"inputSchema":{"properties":
                    dict.fromkeys([*nd.request_for(BRIEF),"abc"],{})}} for name in names]
                def call(name,args):
                    if name=="song_create": return {"job_id":"job"}
                    if name=="song_job_get":
                        return {"id":"job","status":"completed","seed":42,"lm_seed":42,"adapters":[],
                                "songs":[{"id":"song"}]}
                    if name=="library_song_files": return {"audio":str(audio)}
                    return {}
                client.call.side_effect=call
                def complete(audio,out,url,*,confirm,language,expected_audio_sha=None):
                    out.mkdir()
                    nd.atomic_write(out/"submission.json",{"audio_sha256":nd._sha(audio),"provider":"whisper",
                                                           "language_requested":language})
                    nd.atomic_write(out/"receipt.json",{"audio_sha256":nd._sha(audio),"state":"RESPONSE_RECEIVED"})
                    nd.atomic_write(out/"recognition.json",{"provider":"whisper","text":"one two"})
                chosen=intent("reviewed_native")
                capture.side_effect=ValueError("Studio busy before recognition")
                with self.assertRaisesRegex(ValueError,"configuration changed"):
                    nd.execute(BRIEF,root/"wrong-config",URL,abc=ABC,artist=chosen,expected_configuration={"profile":"other"})
                self.assertFalse(any(c.args[0]=="song_create" for c in client.call.call_args_list))
                journal_path=run/"journal_song.json"
                receipt_path=run/"submission-response.json"
                write=nd.atomic_write

                def interrupt(path,value):
                    if path==journal_path and value["state"]=="SUBMITTED":
                        raise OSError("interrupted after receipt")
                    write(path,value)

                with patch.object(nd,"atomic_write",side_effect=interrupt):
                    with self.assertRaisesRegex(OSError,"interrupted after receipt"):
                        nd.execute(BRIEF,run,URL,abc=ABC,artist=chosen,expected_configuration=config)
                receipt=nd.read(receipt_path)
                self.assertEqual(receipt,{"job_id":"job"})
                self.assertEqual(nd.read(journal_path)["state"],"SUBMISSION_ATTEMPTED")
                calls=list(client.call.call_args_list)
                nd.atomic_write(receipt_path,{"status":"running"})
                with self.assertRaisesRegex(ValueError,"No unambiguous job ID"):
                    nd.execute(BRIEF,run,URL,abc=ABC,artist=chosen,expected_configuration=config)
                self.assertEqual(client.call.call_args_list,calls)
                self.assertEqual(nd.read(journal_path)["state"],"SUBMISSION_ATTEMPTED")
                nd.atomic_write(receipt_path,receipt)
                with self.assertRaisesRegex(ValueError,"Studio busy"):
                    nd.execute(BRIEF,run,URL,abc=ABC,artist=chosen,expected_configuration=config)
                evidence=nd.read(run/"native-completion.json")
                self.assertEqual(evidence["job_id"],"job")
                self.assertEqual(evidence["native_completion"]["status"],"not_flagged")
                self.assertFalse((run/"report.json").exists())
                frozen=(run/"native-completion.json").read_bytes()
                capture.side_effect=complete
                result=nd.execute(BRIEF,run,URL,abc=ABC,artist=chosen,expected_configuration=config)
                self.assertEqual((run/"native-completion.json").read_bytes(),frozen)
                self.assertEqual(evidence["native_completion"],result["native_completion"])
                self.assertTrue(result["saved_score_verified"])
                self.assertEqual(result["generation_path"],"reviewed_native")
                self.assertEqual(result["native_completion"]["status"],"not_flagged")
                self.assertEqual(result["native_lyric_schedule"]["status"],"all_blocks_recorded")
                self.assertEqual(result["native_lyric_schedule"]["scheduled_sung_blocks"],1)
                self.assertFalse(result["native_lyric_schedule"]["acoustic_alignment_verified"])
                from yue2_music_director.director_decision import context
                evidence=context("Fixture request",BRIEF,chosen,result,{"observations":[]})
                self.assertEqual(evidence["technical"]["native_lyric_schedule"],result["native_lyric_schedule"])
                self.assertEqual(result["listening_verdict"],"unrated")
                self.assertFalse(result["automatic_acceptance"])
                self.assertEqual(result["lyric_screen"]["WER"]["edits"],0)
                self.assertEqual(result,nd.execute(BRIEF,run,URL,abc=ABC,artist=chosen,expected_configuration=config))
                # Exercise the actual post-production verifier, not a mocked row.
                from yue2_music_director import listening_director as ld
                (root/"native-plan.abc").write_bytes(ABC.encode("utf-8"))
                nd.atomic_write(root/"journal_plan.json",{"state":"COMPLETED","score_sha256":nd.digest(ABC.encode("utf-8"))})
                nd.atomic_write(root/"plan-decision.json",ar.evaluate_plan(ABC,BRIEF,chosen))
                row=ld.verify_take(run,BRIEF,result)
                self.assertEqual(row["audio_sha256"],nd._sha(audio))
                # A separately hashed native spelling/line-ending normalization
                # is allowed only if the musical semantics still match.
                from yue2_music_director.musical_review import review_score
                saved=ABC.replace("\n","\r\n").rstrip()
                (run/"saved-score.abc").write_bytes(saved.encode("utf-8"))
                post=review_score(saved,BRIEF["lyrics"],constraints=chosen["constraints"],max_seconds=BRIEF["duration_seconds"])
                nd.atomic_write(run/"saved-score-review.json",post)
                result["saved_score_review"]=post
                nd.atomic_write(run/"report.json",result)
                self.assertEqual(ld.verify_take(run,BRIEF,result),row)
                changed=saved.replace("D8F8","D8G8")
                (run/"saved-score.abc").write_bytes(changed.encode("utf-8"))
                post=review_score(changed,BRIEF["lyrics"],constraints=chosen["constraints"],max_seconds=BRIEF["duration_seconds"])
                nd.atomic_write(run/"saved-score-review.json",post)
                result["saved_score_review"]=post
                nd.atomic_write(run/"report.json",result)
                with self.assertRaisesRegex(ValueError,"musical semantics"):
                    ld.verify_take(run,BRIEF,result)
                self.assertEqual(sum(c.args[0]=="song_create" for c in client.call.call_args_list),1)
                self.assertEqual(capture.call_count,2)


class FailureInspectionTests(unittest.TestCase):
    def test_existing_demo_inspection_is_read_only(self):
        source=Path(__file__).resolve().parents[1]/"examples/artist-demo/brief.json"
        brief=nd.load_brief(source)
        with tempfile.TemporaryDirectory() as tmp, patch.object(nd,"Client") as factory:
            repo=Path(tmp)
            fixture=repo/"examples/artist-demo"
            fixture.mkdir(parents=True)
            nd.atomic_write(fixture/"brief.json",brief)
            root=repo/"results/drafts"/("artist-"+nd.digest(nd._canonical(brief)))
            draft=root/"draft"
            draft.mkdir(parents=True)
            request=nd.request_for(brief)
            nd.atomic_write(root/"manifest.json",{"brief":brief,"route":"reviewed_native"})
            nd.atomic_write(root/"plan-decision.json",{"score_review":{"metrics":{"score_seconds":180}}})
            nd.atomic_write(draft/"brief.json",brief)
            nd.atomic_write(draft/"request.json",request)
            nd.atomic_write(draft/"journal_song.json",{"job_id":"known","state":"SUBMITTED",
                "brief_sha256":nd.digest(nd._canonical(brief)),
                "request_sha256":nd.digest(nd._canonical(request))})
            client=factory.return_value.connect.return_value
            job={"id":"known","status":"failed","phase":"generation","message":"fixture engine error"}
            client.call.return_value=job
            self.assertEqual(nd.inspect_artist_demo(repo,URL),0)
            client.call.assert_called_once_with("song_job_get",{"job_id":"known","response_format":"concise"})
            self.assertEqual(nd.read(draft/"job-inspection.json"),job)
            self.assertEqual(nd.read(draft/"journal_song.json")["state"],"SUBMITTED")


class OOMRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.intent=intent("reviewed_native")
        config={"profile":"same"}
        request={**nd.request_for(BRIEF),"abc":ABC}
        self.journal={"state":"SUBMITTED","job_id":"failed-song",
                      "brief_sha256":nd.digest(nd._canonical(BRIEF)),
                      "request_sha256":nd.digest(nd._canonical(request)),
                      "reference_configuration":config}
        self.draft=self.root/"draft"
        self.draft.mkdir()
        nd.atomic_write(self.root/"manifest.json",{"schema":"artist-run-v1","brief":BRIEF,
            "intent":self.intent,"route":"reviewed_native","explicit_score_sha256":None})
        nd.atomic_write(self.root/"journal_plan.json",{"state":"COMPLETED","id":"plan",
            "configuration":config,"request_sha256":nd.digest(nd._canonical(ar.plan_request(BRIEF,self.intent))),
            "score_sha256":nd.digest(ABC.encode("utf-8"))})
        nd.atomic_write(self.root/"plan-result.json",{"id":"plan","status":"done","lm_seed":42,"abc":ABC,
            "plans":[{"lm_seed":42,"abc":ABC}]})
        (self.root/"native-plan.abc").write_bytes(ABC.encode("utf-8"))
        nd.atomic_write(self.root/"plan-decision.json",ar.evaluate_plan(ABC,BRIEF,self.intent))
        nd.atomic_write(self.draft/"brief.json",BRIEF)
        nd.atomic_write(self.draft/"request.json",request)
        nd.atomic_write(self.draft/"journal_song.json",self.journal)
        nd.atomic_write(self.draft/"artist-policy.json",{"intent":self.intent,"planner_configuration":config})
        self.failed={"id":"failed-song","status":"failed","songs":[],
            "message":"The graphics card ran out of memory while the engine was loading the models."}

    def test_one_separate_recovery_reuses_score_and_evidence(self):
        with patch.object(ar,"Client") as factory,patch.object(nd,"read_job",return_value=self.failed) as read_job, \
             patch.object(nd,"execute",return_value={"status":"provisional_draft"}) as execute, \
             patch.object(ar,"native_plan") as planner:
            for _ in range(2):
                ar.recover_oom(BRIEF,self.intent,self.root,URL)
            read_job.assert_called_once()
            factory.assert_called_once()
            planner.assert_not_called()
            self.assertEqual(execute.call_args.kwargs["abc"],ABC)
            self.assertEqual(execute.call_args.args[1],self.root/"oom-recovery-1"/"draft")
            self.assertEqual(nd.read(self.draft/"journal_song.json"),self.journal)
            self.assertEqual(nd.read(self.root/"oom-recovery-1"/"recovery.json")["budget"]["score_jobs"],0)

    def test_nonterminal_or_other_failure_cannot_recover(self):
        with patch.object(ar,"Client"),patch.object(nd,"read_job") as read_job,patch.object(nd,"execute") as execute:
            for failure in ({**self.failed,"status":"running"},
                            {**self.failed,"message":"different failure"},
                            {**self.failed,"songs":[{"id":"unexpected"}]}):
                read_job.return_value=failure
                with self.assertRaisesRegex(ValueError,"not a verified terminal"):
                    ar.recover_oom(BRIEF,self.intent,self.root,URL)
            execute.assert_not_called()
            self.assertFalse((self.root/"oom-recovery-1").exists())

    def test_missing_retained_plan_never_plans(self):
        (self.root/"plan-result.json").unlink()
        with patch.object(ar,"Client") as factory,patch.object(nd,"execute") as execute:
            with self.assertRaises(OSError):
                ar.recover_oom(BRIEF,self.intent,self.root,URL)
            factory.assert_not_called()
            execute.assert_not_called()


class NativeComparisonTests(unittest.TestCase):
    def setUp(self):
        OOMRecoveryTests.setUp(self)
        self.reviewed=self.root/"oom-recovery-1"/"draft"
        self.reviewed.mkdir(parents=True)
        for name in ("brief.json","request.json","artist-policy.json"):
            (self.reviewed/name).write_bytes((self.draft/name).read_bytes())
        self.audio=self.root/"reviewed.flac"
        self.audio.write_bytes(b"reviewed fixture")
        sha=nd._sha(self.audio)
        journal={**self.journal,"state":"COMPLETED","job_id":"reviewed-job",
                 "song_id":"reviewed-song","audio_sha256":sha}
        nd.atomic_write(self.reviewed/"journal_song.json",journal)
        self.report={"brief_sha256":journal["brief_sha256"],"request_sha256":journal["request_sha256"],
                     "job_id":journal["job_id"],"song_id":journal["song_id"],
                     "audio":str(self.audio),"audio_sha256":sha,
                     "generation_path":"reviewed_native","saved_score_verified":True,
                     "actual_lyric_conditioning_verified":True,"artistic_intent":self.intent}
        nd.atomic_write(self.reviewed/"report.json",self.report)

    def test_matched_direct_request_and_frozen_identity(self):
        baseline={"status":"provisional_draft","generation_path":"direct_native"}
        with patch.object(nd,"execute",return_value=baseline) as execute, \
             patch.object(ar,"native_plan") as planner,patch.object(ar,"Client") as client:
            for _ in range(2):
                self.assertEqual(ar.comparison_arm(BRIEF,self.intent,self.root,URL),baseline)
            planner.assert_not_called()
            client.assert_not_called()
            folder=self.root/"direct-native-comparison"
            self.assertEqual(execute.call_args.args,(BRIEF,folder/"draft",URL))
            self.assertIsNone(execute.call_args.kwargs.get("abc"))
            self.assertEqual(ar.route_for(execute.call_args.kwargs["artist"]),"direct_native")
            self.assertEqual(execute.call_args.kwargs["expected_configuration"],{"profile":"same"})
            evidence=nd.read(folder/"comparison-result.json")
            self.assertEqual(evidence["comparison"]["difference"],"omit_explicit_abc_from_song_request")
            self.assertEqual(evidence["comparison"]["budget"]["score_jobs"],0)
            self.assertEqual(evidence["saved_score_identity"],"unassessable")
            self.assertFalse(evidence["automatic_winner"])
            self.assertEqual(nd.read(self.reviewed/"report.json"),self.report)

    def test_changed_audio_stops_before_execution(self):
        self.audio.write_bytes(b"modified")
        with patch.object(nd,"execute") as execute:
            with self.assertRaisesRegex(ValueError,"audio identity differs"):
                ar.comparison_arm(BRIEF,self.intent,self.root,URL)
            execute.assert_not_called()

    def test_missing_reviewed_take_stops_before_execution(self):
        (self.reviewed/"report.json").unlink()
        with patch.object(nd,"execute") as execute:
            with self.assertRaisesRegex(ValueError,"Exactly one completed"):
                ar.comparison_arm(BRIEF,self.intent,self.root,URL)
            execute.assert_not_called()

    def test_equal_saved_score_not_claimed_as_new_composition(self):
        folder=self.root/"direct-native-comparison"/"draft"
        def finish(*args,**kwargs):
            folder.mkdir()
            (folder/"saved-score.abc").write_bytes(ABC.encode("utf-8"))
            return {"status":"provisional_draft"}
        with patch.object(nd,"execute",side_effect=finish):
            ar.comparison_arm(BRIEF,self.intent,self.root,URL)
        self.assertEqual(nd.read(folder.parent/"comparison-result.json")["saved_score_identity"],"identical")
