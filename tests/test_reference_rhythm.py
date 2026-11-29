import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from yue2_music_director import reference_rhythm as rr, knowledge_bank as kb

ROOT=Path(__file__).resolve().parents[1]


def note(duration, extra="", step="C", lyric=False):
    return (f'<note><pitch><step>{step}</step><octave>4</octave></pitch>'
            f'<duration>{duration}</duration>{extra}'
            + ('<lyric><text>word</text></lyric>' if lyric else '') + '</note>')


def rest(duration):
    return f'<note><rest/><duration>{duration}</duration></note>'


def score(body):
    return ET.fromstring('<score-partwise><part id="P1"><measure number="1">'
                         '<attributes><divisions>4</divisions></attributes>'
                         +body+'</measure></part></score-partwise>')


class ReferenceRhythmTests(unittest.TestCase):
    def test_written_duration_and_tie_across_measure(self):
        body=(note(4,'<tie type="start"/>',lyric=True)
              +'</measure><measure number="2"><attributes><divisions>8</divisions></attributes>'
              +note(4,'<tie type="stop"/>')+rest(4)+rest(4)+note(8,step="D"))
        r=rr.analyze(score(body))
        self.assertEqual(r["status"],"measured")
        m=r["metrics"]
        self.assertEqual(m["written_attack_count"],2)
        self.assertEqual(m["written_tie_continuations"],1)
        self.assertEqual(m["explicit_note_quarters"],2.5)
        self.assertEqual(m["explicit_rest_quarters"],1)
        self.assertAlmostEqual(m["explicit_rest_duration_fraction"],1/3.5)
        self.assertEqual(m["median_attack_duration_quarters"],1.25)
        self.assertEqual(m["rest_delimited_run_count"],2)
        self.assertEqual(m["longest_rest_delimited_run_quarters"],1.5)
        self.assertEqual(m["longest_explicit_rest_run_quarters"],1)

    def test_whole_stream_abstains(self):
        first=note(4,lyric=True)
        for suffix in ('<backup><duration>4</duration></backup>',
                       note(4,'<chord/>'), note(4,'<grace/>'),
                       note(4,'<tie type="stop"/>'),note(4,'<voice>2</voice>'),
                       note(4,'<tie type="start"/>'),note(4,'<notations><tied type="start"/></notations>')):
            with self.subTest(suffix=suffix):
                r=rr.analyze(score(first+suffix))
                self.assertEqual(r["status"],"unassessable")
                self.assertTrue(all(v is None for v in r["metrics"].values()))

    def test_real_corpus_coverage_report(self):
        report=rr.profile(ROOT/"data/knowledge_bank")
        self.assertEqual(report,rr.profile(ROOT/"data/knowledge_bank"))
        self.assertEqual(report["overall"]["works"],12)
        self.assertEqual(report["overall"]["measured"]+report["overall"]["unassessable"],12)
        self.assertEqual(report["overall"]["metrics"]["written_attack_count"]["n"],report["overall"]["measured"])
        self.assertFalse(report["artistic_acceptance"])
        print("REFERENCE RHYTHM COVERAGE:",json.dumps(
            {"overall":report["overall"],"excluded_reasons":report["excluded_reasons"],
             "works":[{k:r[k] for k in ("work_id","status","reason")} for r in report["works"]]},sort_keys=True))

    def test_cli(self):
        out=StringIO()
        with patch("sys.argv",["knowledge","--repo",str(ROOT),"--reference-rhythm"]),redirect_stdout(out):
            self.assertEqual(kb.main(),0)
        self.assertEqual(json.loads(out.getvalue())["schema"],rr.SCHEMA)

    def test_untimed_grace_opt_in_only(self):
        ornament='<note><grace slash="yes" steal-time-following="20"/><pitch><step>D</step><octave>4</octave></pitch></note>'
        body=note(4,lyric=True)+ornament+note(8,step="E")
        self.assertEqual(rr.analyze(score(body))["status"],"unassessable")
        result=rr.analyze(score(body),ignore_untimed_grace=True)
        self.assertEqual(result["status"],"measured")
        self.assertEqual(result["omitted_untimed_grace_events"],1)
        self.assertEqual(result["metrics"],rr.analyze(score(note(4,lyric=True)+note(8,step="E")))["metrics"])
        for change in (ornament.replace("</note>","<duration>1</duration></note>"),
                       ornament.replace("</note>","<lyric><text>word</text></lyric></note>"),
                       ornament.replace("</note>","<tie type='start'/></note>"),
                       ornament.replace("</note>","<voice>2</voice></note>"),
                       note(4,"<chord/>"),note(4,"<cue/>")):
            with self.subTest(change=change):
                result=rr.analyze(score(note(4,lyric=True)+change+note(8)),ignore_untimed_grace=True)
                self.assertEqual(result["status"],"unassessable")
                self.assertTrue(all(v is None for v in result["metrics"].values()))

    def test_real_corpus_grace_audit(self):
        root=ROOT/"data/knowledge_bank"
        v1=rr.profile(root)
        v2=rr.profile(root,ignore_untimed_grace=True)
        self.assertEqual(v2["coverage_comparison"]["v1_measured"],v1["overall"]["measured"])
        self.assertEqual(v2["coverage_comparison"]["regressed_ids"],[])
        self.assertEqual(v2["overall"]["works"],12)
        before={r["work_id"]:r for r in v1["works"]}
        for row in v2["works"]:
            if before[row["work_id"]]["status"]=="measured":
                self.assertEqual(row["metrics"],before[row["work_id"]]["metrics"])
            if row["status"]=="measured":
                self.assertEqual(row["omitted_untimed_grace_events"],row["notation_inventory"]["grace"])
        print("REFERENCE GRACE AUDIT:",json.dumps({
            "coverage":v2["coverage_comparison"],
            "excluded":v2["excluded_reasons"],
            "works":[{k:r.get(k) for k in ("work_id","status","reason","notation_inventory","omitted_untimed_grace_events")} for r in v2["works"]]},sort_keys=True))
