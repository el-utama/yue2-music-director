import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from yue2_music_director import intent_rubric as ir
from yue2_music_director.cli import main
from test_musical_review import HEADER, group

ABC=HEADER.replace("K:Dm","K:C")+group("verse","C4D4E4F4|","Z|")+group("chorus","G4A4B4c4|","Z|")
LYRICS="[Verse]\nA little light\n[Chorus]\nWe go home"


def item(id,priority,check):
    return {"id":id,"priority":priority,"intent":"Original synthetic test intent",
            "planned_decision":"Compare the declared notation property", "check":check}


def rubric(*items):
    return {"schema":ir.SCHEMA,"items":list(items)}


REGISTER=item("higher","must",{"kind":"adjacent","first":"verse#1","second":"chorus#1",
    "voice":"Vocal","field":"complete_attack_pitch_mean_delta_semitones","op":"ge","target":5})
AUDIO=item("vocal","prefer",{"kind":"deferred","reason":"vocal_delivery"})


class IntentRubricTests(unittest.TestCase):
    def test_evidence_links_and_unknowns(self):
        result=ir.evaluate(ABC,LYRICS,rubric(REGISTER,AUDIO))
        self.assertEqual(result["status"],"review_needed")
        row=result["items"][0]
        self.assertEqual(row["status"],"met")
        self.assertEqual(row["observed"],7)
        self.assertEqual(row["evidence_path"],"/craft/adjacent_contrasts/0/Vocal/complete_attack_pitch_mean_delta_semitones")
        self.assertEqual(result["items"][1]["status"],"unknown")
        self.assertFalse(result["render_authorized"])
        self.assertFalse(result["artistic_acceptance"])
        self.assertEqual(result,ir.evaluate(ABC,LYRICS,rubric(REGISTER,AUDIO)))

    def test_must_unknown_and_failed_not_averaged(self):
        audio={**AUDIO,"priority":"must"}
        result=ir.evaluate(ABC,LYRICS,rubric(REGISTER,audio))
        self.assertEqual(result["blocking_item_ids"],["vocal"])
        self.assertEqual(result["status"],"blocked_or_unassessed")
        failed=copy.deepcopy(REGISTER)
        failed["check"]["target"]=20
        self.assertEqual(ir.evaluate(ABC,LYRICS,rubric(failed))["items"][0]["status"],"not_met")
        missing=copy.deepcopy(REGISTER)
        missing["check"]["second"]="bridge#1"
        self.assertEqual(ir.evaluate(ABC,LYRICS,rubric(missing))["items"][0]["status"],"unknown")
        self.assertEqual(ir.evaluate(ABC,LYRICS,rubric(REGISTER),max_seconds=1)["status"],"blocked_or_unassessed")

    def test_short_motif_and_invalid_score_abstain(self):
        check={"kind":"adjacent","first":"verse#1","second":"chorus#1","voice":"Vocal",
               "field":"relative_window_multiset_jaccard","op":"le","target":0.5}
        short=ABC.replace("G4A4B4c4|","G16|")
        self.assertEqual(ir.evaluate(short,LYRICS,rubric(item("motif","must",check)))["items"][0]["status"],"unknown")
        invalid=ABC.replace("G4A4B4c4|","G4A4B4c2|")
        self.assertEqual(ir.evaluate(invalid,LYRICS,rubric(REGISTER))["items"][0]["status"],"unknown")

    def test_validation_and_cli_no_calls_or_overwrite(self):
        for spec in (rubric(REGISTER,REGISTER),rubric(),rubric({**REGISTER,"priority":"optional"})):
            with self.assertRaises(ValueError):
                ir.validate(spec)
        for value in (True,float("nan"),"5"):
            bad=copy.deepcopy(REGISTER); bad["check"]["target"]=value
            with self.assertRaises(ValueError):
                ir.validate(rubric(bad))
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            p=Path(tmp)
            a=p/"a.abc"; a.write_text(ABC,encoding="utf-8")
            l=p/"l.txt"; l.write_text(LYRICS,encoding="utf-8")
            s=p/"r.json"; s.write_text(json.dumps(rubric(REGISTER)),encoding="utf-8")
            o=p/"out.json"
            args=["score-review",str(a),"--lyrics",str(l),"--rubric",str(s),"--out",str(o)]
            self.assertEqual(main(args),0)
            self.assertEqual(json.loads(o.read_text(encoding="utf-8"))["status"],"specified_score_checks_met")
            saved=o.read_bytes()
            self.assertEqual(main(args),2)
            self.assertEqual(o.read_bytes(),saved)
            client.assert_not_called()
