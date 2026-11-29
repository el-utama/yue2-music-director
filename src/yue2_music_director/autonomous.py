"""One confirmed natural-language job; bounded text and native stages."""
from pathlib import Path
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import uuid

from . import creative_core as cc, director_decision as dd, listening_director as ld
from . import native_draft as nd, artist_run
from .creative_provider import TextProvider, ROLES
from .mcp import MCPError, configured_endpoint
from .lyricist import COMPACT_FORM, DEFAULT_DURATION
from .prosody import parse_lyrics
from . import creative_direction as cd, typed_creative as tc
from . import style_selection as ss, autonomous_knowledge as ak

LEGACY_POLICY="reviewed-score-v1"
CHORUS_POLICY="reviewed-score-v6-chorus"
POLICY="reviewed-score-v7-lyric-evidence"
CHORUS_POLICIES=(CHORUS_POLICY,POLICY)
STRUCTURED_POLICIES=(cd.STRUCTURED_POLICY,*CHORUS_POLICIES)
DIRECTION_POLICIES=(cd.PREVIOUS_POLICY,cd.POLICY,*STRUCTURED_POLICIES)
TIMING_POLICIES=(cd.POLICY,*STRUCTURED_POLICIES)
POLICIES=(LEGACY_POLICY,*DIRECTION_POLICIES,tc.POLICY)


def freeze(path, value):
    if path.exists():
        if nd.read(path)!=value:
            raise ValueError("Retained contract differs: "+path.name)
    else:
        nd.atomic_write(path,value)


def make_inputs(result, identity):
    music=result["composition"]
    brief={"title":music["title"],"style":music["style"],"lyrics":result["lyrics"],
           "language":identity["language"],"duration_seconds":identity["duration_seconds"],
           "seed":int(nd.digest(nd._canonical(identity))[:8],16) % (2**31)}
    purposes={f"{g['name']}#{g['occurrence']}":"Native musical development within the creative brief."
              for g in parse_lyrics(brief["lyrics"])}
    constraints={}
    if identity.get("production_policy") in DIRECTION_POLICIES:
        opening=cd.validate_opening(music,brief["lyrics"])["opening"]
        constraints["opening"]={"mode":"must","value":opening}
        if identity["production_policy"] in TIMING_POLICIES:
            constraints["opening_timing"]={"mode":"must","value":opening}
    intent={"schema":"artist-intent-v1","route":"reviewed_native",
          "concept":music["concept"],"emotional_arc":music["emotional_arc"],"performance":music["performance"],
          "section_purposes":purposes,"constraints":constraints,"retain_soft_flags":{},"follow_lyrics":True,
          "budget":{"score_jobs":1,"song_jobs":1,"recognition_calls":1}}
    if identity.get("production_policy") in CHORUS_POLICIES:
        from .chorus_review import approval_flags
        intent["retain_soft_flags"]=approval_flags(result["review"],brief["lyrics"])
    if identity.get("production_policy")==tc.POLICY:
        intent.update(tc.intent_fields(music,identity["creative_spec"],brief["lyrics"]))
    return brief,artist_run.validate_intent(intent)


def launch(repo, job, request, language, duration, url, *, confirm=False,
           provider_factory=None, retry_role=None, typed_spec=None, artist_profile=None, style_id=None,
           knowledge_query=None, confirm_knowledge_context=False, knowledge_auto=False, approve_audio_sha=None):
    if typed_spec is not None:
        typed_spec=tc.validate_spec(typed_spec)
    if artist_profile is not None:
        from .artist_memory import validate_selection
        artist_profile=validate_selection(artist_profile)
        if typed_spec is None:
            raise ValueError("Artist profile selection requires a compiled typed spec")
    cc.validate_job(job,request,language,duration)
    url=configured_endpoint(url)
    print("Job:",job,flush=True)
    print("Duration cap:", duration, "seconds", flush=True)
    if artist_profile is not None:
        print("Artist profile:",artist_profile.get("display_name",artist_profile["artist"]),"revision",artist_profile["revision"],flush=True)
        print("Typed profile requirements will be sent only during confirmed production.",flush=True)
    print("Budget: up to four text stages, one native composition plan, one native song, one explicit ASR, two CPU excerpts.",flush=True)
    if retry_role is not None and (retry_role not in ROLES or not confirm):
        raise ValueError("Retry requires a valid text role and explicit confirmation")
    if confirm_knowledge_context and not confirm:
        raise ValueError("Knowledge transfer confirmation requires --confirm-run")
    jobs=repo/"results/autonomous"
    root=jobs/job
    if approve_audio_sha is not None:
        if (not confirm or retry_role is not None
                or not re.fullmatch(r"[0-9a-f]{64}", approve_audio_sha)):
            raise ValueError("Root audio recovery requires confirmation, exact lowercase SHA-256 and no text retry")
        check_root_audio_recovery(root)
    if not confirm:
        knowledge=ak.resolve(repo,root,knowledge_query,confirmed=False,consent=False,auto=knowledge_auto,request=request)
        if knowledge is not None:
            print("Local knowledge preview:",json.dumps(knowledge,ensure_ascii=True,indent=2),flush=True)
        selected=ss.resolve(repo,root,style_id)
        if selected is not None:
            print("Selected style:",selected["id"],selected["style"],flush=True)
        print("Plan only; zero provider or Studio calls.",flush=True)
        return 0
    with ld.lock(jobs/".active",context={"job":job,"root":root.relative_to(repo).as_posix(),"stage":"autonomous"}):
        if approve_audio_sha is not None:
            check_root_audio_recovery(root)
        selected=ss.resolve(repo,root,style_id)
        knowledge=ak.resolve(repo,root,knowledge_query,confirmed=True,consent=confirm_knowledge_context,auto=knowledge_auto,request=request)
        if knowledge is not None:
            print("Confirmed knowledge context:",knowledge.get("status","matched"),"; bounded numeric descriptors only if matched.",flush=True)
        if not root.exists():
            preflight_new_job(repo,url)
        provider=provider_factory() if provider_factory else TextProvider.for_repo(repo)
        if selected is not None:
            print("Selected style:",selected["id"],selected["style"],flush=True)
        identity={"schema":"autonomous-job-v1","job":job,"request":request,"language":language,
                  "duration_seconds":duration,"provider":provider.identity(),"studio_url":url,"production_policy":tc.POLICY if typed_spec is not None else POLICY}
        if typed_spec is not None:
            identity["creative_spec"]=typed_spec
        if artist_profile is not None:
            identity["artist_profile"]=artist_profile
        if selected is not None:
            identity["style_recipe"]=selected
        if knowledge is not None:
            identity["knowledge_context"]=knowledge
        if retry_role is not None:
            if (not (root/(retry_role+".attempt.json")).is_file()
                    or (root/(retry_role+".json")).exists()
                    or (root/(retry_role+".retry-1.attempt.json")).exists()):
                raise ValueError("Only one explicit retry of an existing unresolved text stage is permitted")
        if root.exists():
            previous=nd.read(root/"job.json")
            if previous.get("production_policy") not in POLICIES:
                raise ValueError("Legacy job retained unchanged; use --inspect-ending, not a new production route on this job")
            if (previous["production_policy"]==tc.POLICY)!=(typed_spec is not None):
                raise ValueError("Retained typed job must use its exact specification")
            identity["production_policy"]=previous["production_policy"]
            if "song_form" in previous:
                if previous["song_form"] != COMPACT_FORM:
                    raise ValueError("Unknown frozen song form")
                identity["song_form"] = COMPACT_FORM
            if previous!=identity:
                raise ValueError("Retained job identity differs")
        else:
            identity["song_form"] = COMPACT_FORM
            root.mkdir(parents=True,exist_ok=False)
            nd.atomic_write(root/"job.json",identity)
        if (root/"plan-stop.json").exists():
            raise ValueError("Stopped plan retained; use --review-plan or explicit --continue-plan")
        print("Creative stages",flush=True)
        result=cc.prepare(root,provider,request,language,duration,retry_role=retry_role,duration_guidance=True,
                          direction_guidance=identity["production_policy"] in DIRECTION_POLICIES,
                          timing_guidance=identity["production_policy"] in TIMING_POLICIES,
                          structured_direction=identity["production_policy"] in STRUCTURED_POLICIES,
                          scoped_chorus_review=identity["production_policy"] in CHORUS_POLICIES,
                          lyric_craft_review=identity["production_policy"]==POLICY,
                          typed_spec=identity.get("creative_spec"),style_recipe=identity.get("style_recipe"),
                          song_form=identity.get("song_form"), knowledge=ak.retained_snapshot(identity))
        freeze(root/"creative-result.json",result)
        if result["review"]["decision"]!="retain":
            print("Editorial stop. No native generation:",root/"creative-result.json",flush=True)
            return 2
        brief,intent=make_inputs(result,identity)
        freeze(root/"brief.json",brief)
        freeze(root/"intent.json",intent)
        brief=nd.load_brief(root/"brief.json")
        recovery = {"approve_audio_sha": approve_audio_sha} if approve_audio_sha is not None else {}
        return produce(repo,root,request,brief,intent,url,provider,retry_role=retry_role,
                       strict_duration=identity.get("song_form") == COMPACT_FORM, **recovery)


def preflight_new_job(repo,url):
    """Block known local prerequisites before spending any hosted completion."""
    from . import readiness
    from .lock_status import LOCKS
    # The caller already owns the autonomous lock. Other production locks
    # are independent; do not wait on, recover, or alter their owners.
    if any(os.path.lexists(repo/LOCKS[name]) for name in ("drafts","critic")):
        raise ValueError("Other local production lock present; inspect --locks before new production")
    print("Read-only Studio prerequisites",flush=True)
    try:
        readiness.native_preflight(url)
    except readiness.ERRORS:
        raise ValueError("Studio preflight failed before hosted work; check --ready, FFmpeg, idle state, native schemas and stock configuration") from None
    print("Studio prerequisites passed; actual plan and submission will be checked again.",flush=True)


def check_root_audio_recovery(root):
    """Do not turn explicit recovery into a fresh creative or native job."""
    production = root / "production"
    draft = production / "draft"
    required = [root / name for name in ("job.json", "creative-result.json", "brief.json", "intent.json",
                 "composer.json", "composer.attempt.json", "reviewer.json", "reviewer.attempt.json")]
    required += [production / name for name in ("manifest.json", "journal_plan.json", "plan-result.json",
                 "plan-receipt.json", "native-plan.abc", "plan-decision.json")]
    required += [draft / name for name in ("journal_song.json", "acoustic.json", "request.json", "artist-policy.json")]
    if not all(p.is_file() for p in required) or (root / "plan-stop.json").exists():
        raise ValueError("Root audio recovery requires an existing completed reviewed-native draft")
    identity = nd.read(root / "job.json")
    spec = identity.get("creative_spec") or {}
    lyric_files = ("operator-lyrics.json",) if spec.get("lyrics") is not None else ("lyricist.json", "lyricist.attempt.json")
    if (not all((root / n).is_file() for n in lyric_files)
            or nd.read(production / "journal_plan.json").get("state") != "COMPLETED"
            or nd.read(draft / "journal_song.json").get("state") != "COMPLETED"
            or nd.read(production / "plan-decision.json").get("decision") != "retain"):
        raise ValueError("Root audio recovery requires completed retained creative, plan and song evidence")


def produce(repo,root,request,brief,intent,url,provider,*,retry_role=None,fitted_abc=None,planner_configuration=None,approve_audio_sha=None,strict_duration=False):
    production=root/"production"
    # Same shared guards used by existing launchers. Native runner owns its
    # existing attempt and receipt semantics, not a second submission path.
    owner_context={"root":root.relative_to(repo).as_posix(),"stage":"native_and_listening"}
    with ld.lock(repo/"results/drafts/.active",context=owner_context), ld.lock(repo/"results/.critic-active",context=owner_context):
        print("Native production",flush=True)
        if fitted_abc is None:
            recovery = {"approve_audio_sha": approve_audio_sha} if approve_audio_sha is not None else {}
            report=artist_run.run(brief,intent,production,url,**recovery)
        else:
            report=nd.execute(brief,production/"draft",url,abc=fitted_abc,artist=intent,
                              expected_configuration=planner_configuration,approve_audio_sha=approve_audio_sha)
        if report["status"]=="artistic_plan_stopped":
            stopped={"schema":"autonomous-plan-stop-v1","status":"plan_review_required",
                     "decision":report["decision"],"automatic_acceptance":False,
                     "song_jobs":0,"recognition_calls":0,"revision_authorized":False}
            freeze(root/"plan-stop.json",stopped)
            print("Plan blocked before song synthesis; see",root/"plan-stop.json",flush=True)
            print("No song, ASR, MOSS or Director calls; no automatic retry.",flush=True)
            return 2
        row=ld.verify_take(production/"draft",brief,report)
        if report.get("artistic_intent")!=intent:
            raise ValueError("Native artistic intent mismatch")
        if strict_duration:
            actual = report["acoustic"].get("duration_seconds")
            cap = brief["duration_seconds"]
            if type(actual) not in (int, float) or not 0 < actual <= cap:
                print("Audio duration requires review:", actual, "seconds; cap:", cap, flush=True)
                return 2
        print("Retained audio:",row["audio"],flush=True)
        print("Neutral audio evaluation",flush=True)
        packet=ld.listen(production,brief,intent,row,url)
    print("Director judgment",flush=True)
    decision=cc.stage(root,"director",dd,provider,dd.context(request,brief,intent,report,packet),retry=retry_role=="director")
    return finalize_result(root,report,row,decision)


def finalize_result(root,report,row,decision):
    production=root/"production"
    technical=report["headroom_pass"] and report["duration_cap_screen_pass"]
    if "native_completion" in report:
        from .native_completion import blocks_provisional
        technical=technical and not blocks_provisional(report["native_completion"])
    status=("provisional" if technical and decision["decision"]=="retain_provisional"
            else "review_required")
    final={"schema":"autonomous-result-v1","status":status,"song_id":report["song_id"],
           "audio":row["audio"],"audio_sha256":row["audio_sha256"],"director":decision,
           "automatic_acceptance":False,"human_listening_verdict":"pending",
           "brief_sha256":nd._sha(root/"brief.json"),
           "native_report_sha256":nd._sha(production/"draft/report.json"),
           "listening_packet_sha256":nd._sha(production/"neutral-listening/review-packet.json"),
           "revision_authorized":False}
    if "native_completion" in report:
        final["native_completion"]=report["native_completion"]
    path=root/"result.json"
    if report.get("status")=="technical_review_required":
        # Historical completed results are immutable. If this exact legacy
        # result already exists, warn explicitly instead of rewriting it.
        if path.is_file() and nd.read(path)==final:
            print("Historical result retained; draft technical review required.",flush=True)
            print("Status: review_required (current diagnostic; historical receipt unchanged)",flush=True)
            print("Result:",path,flush=True)
            return 0
        reasons=["native_draft_technical_review_required"]
        if not report["headroom_pass"]:
            reasons.append("headroom_screen")
        if not report["duration_cap_screen_pass"]:
            reasons.append("duration_cap_screen")
        if report.get("audio_identity_recovery") is not None:
            reasons.append("audio_identity_recovery_waveform_equivalence_unverified")
        if "native_completion" in report and blocks_provisional(report["native_completion"]):
            reasons.append("native_completion_review")
        final.update(status="review_required",technical_review_reasons=reasons)
        status=final["status"]
    freeze(path,final)
    print("Status:",status,flush=True)
    print("Director:",decision["rationale"],flush=True)
    print("Result:",root/"result.json",flush=True)
    print("No automatic acceptance, finishing or additional generation.",flush=True)
    return 0


def retry_continuation_director(repo,job,url,*,confirm=False,provider_factory=None):
    """One explicit child-scoped text retry; all music/listening is retained."""
    from .retained_source import continuation_before_director
    cc.validate_job(job,"placeholder","en",195)
    url=configured_endpoint(url)
    if not confirm:
        raise ValueError("Child Director retry requires --confirm-run")
    jobs=repo/"results/autonomous"
    root=jobs/job/"continuation-1"
    with ld.lock(jobs/".active",context={"job":job,"root":root.relative_to(repo).as_posix(),"stage":"director_retry"}):
        if (not (root/"director.attempt.json").is_file()
                or (root/"director.json").exists()
                or (root/"director.retry-1.attempt.json").exists()
                or (root/"result.json").exists()):
            raise ValueError("Only one explicit retry of the unresolved continuation Director is permitted")
        source=continuation_before_director(repo,job)
        identity=source["identity"]
        if identity.get("studio_url")!=url:
            raise ValueError("Retained Studio endpoint differs")
        brief,intent,report,row,packet=(source[k] for k in ("brief","intent","report","row","packet"))
        data=dd.context(identity["request"],brief,intent,report,packet)
        attempt=nd.read(root/"director.attempt.json")
        if attempt!={"role":"director","provider":identity["provider"],"prompt":dd.PROMPT,"input":data}:
            raise ValueError("Retained Director inputs or contract differ; no replay under a changed policy")
        provider=provider_factory() if provider_factory else TextProvider.for_repo(repo)
        if provider.identity()!=identity["provider"]:
            raise ValueError("Retained provider identity differs")
        print("Continuation Director retry: one text completion; zero native/ASR/MOSS calls.",flush=True)
        decision=cc.stage(root,"director",dd,provider,data,retry=True)
        # Do not finalize against altered native/listening artifacts.
        if continuation_before_director(repo,job)!=source:
            raise ValueError("Retained continuation evidence changed during Director retry")
        return finalize_result(root,report,row,decision)


def continue_plan(repo,job,url,*,confirm=False,provider_factory=None,retry_role=None,approve_tempo=None,approve_audio_sha=None,approve_intro=False):
    """One distinct continuation of a retained stopped plan, without replanning."""
    from . import retained_plan_review as stopped
    approved_edit = approve_intro or approve_tempo is not None
    if approve_intro and approve_tempo is not None:
        raise ValueError("Choose one score edit to approve")
    if approve_audio_sha is not None:
        if not confirm or retry_role is not None or not approved_edit:
            raise ValueError("Audio recovery requires confirmed continuation and its score approval")
        import re
        if not re.fullmatch(r"[0-9a-f]{64}",approve_audio_sha):
            raise ValueError("Supply the full lowercase SHA-256 of the current audio")
    if retry_role is not None:
        if approved_edit:
            raise ValueError("Director retry uses the frozen child; omit score approval")
        if retry_role!="director":
            raise ValueError("Only the child Director role can be retried on a continuation")
        return retry_continuation_director(repo,job,url,confirm=confirm,provider_factory=provider_factory)
    cc.validate_job(job,"placeholder","en",195)
    url=configured_endpoint(url)
    jobs=repo/"results/autonomous"
    parent=jobs/job
    if not confirm:
        if approved_edit:
            raise ValueError("Score edit approval requires --confirm-run")
        print("Continuation plan only; zero provider or Studio calls.",flush=True)
        return 0
    with ld.lock(jobs/".active",context={"job":job,"root":parent.relative_to(repo).as_posix(),"stage":"continuation"}):
        identity=nd.read(parent/"job.json")
        if (identity.get("job")!=job or identity.get("production_policy") not in POLICIES
                or identity.get("studio_url")!=url):
            raise ValueError("Retained job or Studio endpoint differs")
        cc.validate_job(job,identity["request"],identity["language"],identity["duration_seconds"])
        review=stopped.inspect(repo,job)
        old=nd.read(parent/"production/plan-decision.json")
        if not approved_edit and (review["previous_status"]!="unassessable"
                or not any(x.get("code")=="unsupported_local_notation" for x in old["score_review"]["unknowns"])
                or review["current_decision"]["decision"]!="retain"):
            raise ValueError("Only a formerly unsupported plan now retained by review may continue")
        provider=provider_factory() if provider_factory else TextProvider.for_repo(repo)
        if provider.identity()!=identity["provider"]:
            raise ValueError("Retained provider identity differs")
        for role in ("composer","lyricist","reviewer"):
            if role=="lyricist" and identity.get("creative_spec",{}).get("lyrics") is not None:
                if not (parent/"operator-lyrics.json").is_file():
                    raise ValueError("Retained operator lyrics missing")
                continue
            if not (parent/(role+".json")).is_file() or not (parent/(role+".attempt.json")).is_file():
                raise ValueError("Retained creative receipt missing")
        result=cc.prepare(parent,provider,identity["request"],identity["language"],
                          identity["duration_seconds"],duration_guidance=True,
                          direction_guidance=identity["production_policy"] in DIRECTION_POLICIES,
                          timing_guidance=identity["production_policy"] in TIMING_POLICIES,
                          structured_direction=identity["production_policy"] in STRUCTURED_POLICIES,
                          scoped_chorus_review=identity["production_policy"] in CHORUS_POLICIES,
                          lyric_craft_review=identity["production_policy"]==POLICY,
                          typed_spec=identity.get("creative_spec"),style_recipe=identity.get("style_recipe"),
                          song_form=identity.get("song_form"), knowledge=ak.retained_snapshot(identity))
        if nd.read(parent/"creative-result.json")!=result or result["review"]["decision"]!="retain":
            raise ValueError("Retained creative result differs")
        brief,intent=make_inputs(result,identity)
        if nd.load_brief(parent/"brief.json")!=brief or nd.read(parent/"intent.json")!=intent:
            raise ValueError("Retained creative brief or intent differs")
        source=parent/"production"
        manifest={"schema":"artist-run-v1","brief":brief,"intent":intent,"route":"reviewed_native",
                  "explicit_score_sha256":None}
        if nd.read(source/"manifest.json")!=manifest:
            raise ValueError("Retained production manifest differs")
        fit=None
        intro_preview=None
        score_name=None
        fitted_abc=None
        if approve_tempo is not None:
            from . import duration_fit as df
            if identity["production_policy"] not in STRUCTURED_POLICIES or any(k in identity for k in ("creative_spec","artist_profile","style_recipe","knowledge_context")):
                raise ValueError("Duration recovery currently requires a plain structured autonomous job")
            if [x.get("code") for x in old["score_review"]["hard_violations"]]!=["score_clock_exceeds_cap"] or old["score_review"]["soft_flags"]:
                raise ValueError("Original stop is not duration-only")
            fit,candidate=df.propose((source/"native-plan.abc").read_bytes().decode("utf-8"),brief,intent,request=identity["request"])
            if candidate is None or fit["candidate_tempo_bpm"]!=approve_tempo:
                raise ValueError("No matching eligible duration candidate; preview and approve exact BPM")
            fitted_abc,brief,intent=candidate["abc"],candidate["brief"],candidate["intent"]
            review={"current_decision":candidate["review"]}
            score_name="duration-fit.abc"
        elif approve_intro:
            abc=(source/"native-plan.abc").read_bytes().decode("utf-8")
            if nd.digest(abc.encode("utf-8"))!=review["current_decision"]["score_review"]["score_sha256"]:
                raise ValueError("Retained score changed after review")
            intro_preview,candidate=stopped.propose_intro(abc,brief,intent,review["current_decision"]["score_review"])
            if candidate is None:
                raise ValueError("Instrumental intro candidate unavailable: "+intro_preview["reason"])
            fitted_abc=candidate["abc"]
            review={"current_decision":candidate["review"]}
            score_name=stopped.INTRO_SCORE
        files=("manifest.json","journal_plan.json","plan-result.json","plan-receipt.json","native-plan.abc")
        contract={"schema":"retained-plan-continuation-v1","parent_job":job,
                  "original_job_sha256":nd._sha(parent/"job.json"),
                  "original_stop_sha256":nd._sha(parent/"plan-stop.json"),
                  "original_plan_decision_sha256":nd._sha(source/"plan-decision.json"),
                  "source_files":{name:nd._sha(source/name) for name in files},
                  "review":review["current_decision"],
                  "budget":{"new_score_jobs":0,"song_jobs":1,"recognition_calls":1,"cpu_excerpts":2,"director_calls":1}}
        if fit is not None:
            contract.update(schema=df.FIT_SCHEMA,fit=fit,approved_tempo_bpm=approve_tempo)
        elif intro_preview is not None:
            contract.update(schema=stopped.INTRO_SCHEMA,intro_preview=intro_preview)
        root=parent/"continuation-1"
        production=root/"production"
        if approve_audio_sha is not None:
            journal_path=production/"draft/journal_song.json"
            if not journal_path.is_file() or nd.read(journal_path).get("state")!="COMPLETED":
                raise ValueError("No completed continuation audio to recover; cannot submit a song")
        if root.exists():
            if nd.read(root/"continuation.json")!=contract:
                raise ValueError("Retained continuation identity differs")
            if (not production.is_dir() or any(not (production/name).is_file() for name in files)
                    or not (root/"brief.json").is_file() or not (root/"intent.json").is_file()):
                raise ValueError("Incomplete continuation initialization; preserve evidence")
            for name in files:
                if nd._sha(production/name)!=contract["source_files"][name]:
                    raise ValueError("Retained continuation source differs: "+name)
        else:
            root.mkdir(exist_ok=False)
            nd.atomic_write(root/"continuation.json",contract)
            production.mkdir()
            for name in files:
                with (production/name).open("xb") as stream:
                    stream.write((source/name).read_bytes())
                if nd._sha(production/name)!=contract["source_files"][name]:
                    raise ValueError("Source changed during continuation initialization")
            nd.atomic_write(root/"brief.json",brief)
            nd.atomic_write(root/"intent.json",intent)
            if score_name is not None:
                with (production/score_name).open("xb") as stream:
                    stream.write(fitted_abc.encode("utf-8"))
                nd.atomic_write(production/"plan-decision.json",contract["review"])
        if fit is not None:
            df.verify_frozen(parent,root,contract)
        elif intro_preview is not None:
            stopped.verify_frozen_intro(parent,root,contract)
        freeze(root/"brief.json",brief)
        freeze(root/"intent.json",intent)
        print("Continuation:",root,flush=True)
        print("Budget: zero new composition plans, one native song, one ASR, two CPU excerpts, one Director.",flush=True)
        if fit is not None:
            print("Approved tempo:",approve_tempo,"BPM; original plan preserved.",flush=True)
        elif intro_preview is not None:
            print("Approved instrumental intro:",intro_preview["vocal_notes_replaced_by_rests"],"notes replaced by rests.",flush=True)
        if score_name is not None:
            return produce(repo,root,identity["request"],brief,intent,url,provider,
                           strict_duration=identity.get("song_form") == COMPACT_FORM,
                           fitted_abc=fitted_abc,planner_configuration=nd.read(source/"journal_plan.json")["configuration"],
                           **({"approve_audio_sha":approve_audio_sha} if approve_audio_sha is not None else {}))
        return produce(repo,root,identity["request"],brief,intent,url,provider,
                       strict_duration=identity.get("song_form") == COMPACT_FORM)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--url",required=True)
    p.add_argument("--job")
    p.add_argument("--continue-plan",metavar="JOB",help="Explicit continuation of a reviewed stopped plan")
    p.add_argument("--approve-tempo",type=int,help="Approve exact previewed BPM for a duration-only --continue-plan; requires --confirm-run")
    p.add_argument("--approve-intro", action="store_true", help="Approve the previewed vocal-free intro with --continue-plan and --confirm-run")
    p.add_argument("--approve-audio-sha",help="Explicitly approve the current full SHA-256 of a completed edited continuation before ASR")
    p.add_argument("--request")
    p.add_argument("--style-id",help="Explicit original preset ID, e.g. trap-001; frozen for the job")
    p.add_argument("--knowledge-query",help="Local historical knowledge lexical preview; frozen for a confirmed job")
    p.add_argument("--knowledge-auto",action="store_true",help="Derive a local historical lexical query from the song brief; abstain if no match")
    p.add_argument("--confirm-knowledge-context",action="store_true",help="Authorize only numeric historical descriptors to Composer and Lyricist with --confirm-run")
    p.add_argument("--creative-spec",type=Path,help="Optional explicit typed requirements and exact lyrics JSON")
    p.add_argument("--artist-profile",help="Explicit local artist display name or ID for a new typed job; --creative-spec supplies overrides")
    p.add_argument("--profile-revision",type=int,help="Pin an artist profile revision (default: latest)")
    p.add_argument("--language",choices=sorted(cc.SUPPORTED))
    p.add_argument("--duration", type=int, help="Hard duration cap in seconds (default: aim for 180, allow up to 190)")
    p.add_argument("--confirm-run",action="store_true",
                   help="Authorize up to four external text stages, one native score plan, one local song, ASR and two CPU excerpts")
    p.add_argument("--retry-text",choices=ROLES,help="One explicitly authorized retry of the named unresolved text stage")
    a=p.parse_args()
    try:
        repo=a.repo.resolve()
        if a.continue_plan is not None:
            if any(x is not None for x in (a.job,a.request,a.language,a.duration,a.creative_spec,a.artist_profile,a.profile_revision,a.style_id,a.knowledge_query)) or a.confirm_knowledge_context or a.knowledge_auto:
                raise ValueError("Continuation does not allow job or brief overrides")
            return continue_plan(repo,a.continue_plan,a.url,confirm=a.confirm_run,retry_role=a.retry_text,approve_tempo=a.approve_tempo,approve_audio_sha=a.approve_audio_sha,approve_intro=a.approve_intro)
        if a.approve_intro or a.approve_tempo is not None:
            raise ValueError("Score approval requires --continue-plan")
        if a.approve_audio_sha is not None and (not a.job or not a.confirm_run or a.retry_text):
            raise ValueError("Root audio approval requires existing --job, --confirm-run and no text retry")
        if a.retry_text and not a.job:
            raise ValueError("Text recovery requires the existing --job ID")
        job=a.job or ("song-"+uuid.uuid4().hex[:12])
        # Validate path component before reading an existing job.
        cc.validate_job(job,"placeholder","en",195)
        saved=repo/"results/autonomous"/job/"job.json"
        if a.approve_audio_sha is not None:
            check_root_audio_recovery(saved.parent)
        typed_spec=None
        artist_profile=None
        if a.profile_revision is not None and a.artist_profile is None:
            raise ValueError("--profile-revision requires --artist-profile")
        if saved.is_file() and a.artist_profile is not None:
            raise ValueError("Existing job already freezes its profile; resume with --job only")
        if a.creative_spec is not None:
            from .creative_provider import strict_json
            if a.creative_spec.stat().st_size>100000:
                raise ValueError("Creative specification exceeds size limit")
            override=strict_json(a.creative_spec.read_bytes().decode("utf-8-sig"))
            typed_spec=override if a.artist_profile is not None else tc.validate_spec(override)
        if a.artist_profile is not None:
            from .artist_memory import compile_spec
            compiled=compile_spec(repo,a.artist_profile,revision=a.profile_revision,overrides=typed_spec)
            typed_spec=compiled["spec"]
            artist_profile={k:compiled[k] for k in ("artist","revision","profile_sha256","display_name") if k in compiled}
        if saved.is_file():
            previous=nd.read(saved)
            artist_profile=previous.get("artist_profile")
            if typed_spec is None:
                typed_spec=previous.get("creative_spec")
            request=a.request if a.request is not None else previous["request"]
            language=a.language if a.language is not None else previous["language"]
            duration=a.duration if a.duration is not None else previous["duration_seconds"]
        else:
            if a.request is None:
                print("Song idea:",flush=True)
                request=input()
            else:
                request=a.request
            language=a.language or "en"
            duration=a.duration if a.duration is not None else DEFAULT_DURATION
            if a.duration is None:
                print("Song target: 3:00, with up to 10 seconds for a natural ending.", flush=True)
        return launch(repo,job,request,language,duration,a.url,confirm=a.confirm_run,retry_role=a.retry_text,typed_spec=typed_spec,artist_profile=artist_profile,style_id=a.style_id,
                      knowledge_query=a.knowledge_query,confirm_knowledge_context=a.confirm_knowledge_context,knowledge_auto=a.knowledge_auto,
                      **({"approve_audio_sha":a.approve_audio_sha} if a.approve_audio_sha is not None else {}))
    except (OSError,ValueError,KeyError,TypeError,MCPError,subprocess.SubprocessError,EOFError,sqlite3.Error) as e:
        print("ERROR:",e,file=sys.stderr,flush=True)
        print("Preserve job and receipts. Resume only the same job; no blind retry.",file=sys.stderr,flush=True)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
