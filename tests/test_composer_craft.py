import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director.composer_craft import analyze
from yue2_music_director.musical_review import review_score
from yue2_music_director.cli import main
from test_musical_review import HEADER, group, ABC, LYRICS


class ComposerCraftTests(unittest.TestCase):
    def test_transposition_and_variation_are_distinct(self):
        score=HEADER.replace("K:Dm","K:C")+group("verse",'"C"C4D4E4F4|C4D4E4F4|',"Z2|")
        score+=group("chorus",'"G"G4A4B4c4|G4A4B4c4|',"Z2|")
        score+=group("bridge",'"Am"A8z4E4|F4E4D4C4|',"Z2|")
        report=analyze(score)
        self.assertEqual(report["status"],"measured")
        verse,chorus,bridge=report["sections"]
        self.assertEqual(verse["Vocal"]["repeated_relative_bar_occurrences"],1)
        self.assertEqual(verse["Vocal"]["four_attack_windows"],5)
        self.assertEqual(report["adjacent_contrasts"][0]["Vocal"]["relative_window_multiset_jaccard"],1)
        self.assertLess(report["adjacent_contrasts"][1]["Vocal"]["relative_window_multiset_jaccard"],1)
        self.assertEqual(bridge["Vocal"]["internal_silent_gap_count"],1)
        self.assertEqual(bridge["Vocal"]["longest_internal_silent_gap_seconds"],.5)
        self.assertEqual(verse["harmony_symbols"]["explicit_symbol_count"],1)
        self.assertIsNone(report["adjacent_contrasts"][0]["Ins"]["relative_window_multiset_jaccard"])
        self.assertFalse(report["artistic_quality_assessed"])

    def test_ties_and_empty_sections(self):
        report=analyze(ABC)
        intro,verse,chorus,final,outro=report["sections"]
        self.assertEqual(intro["Vocal"]["attack_count"],0)
        self.assertEqual(verse["Vocal"]["attack_count"],2)
        self.assertEqual(verse["Vocal"]["four_attack_windows"],0)
        self.assertEqual(chorus["harmony_symbols"]["last_explicit_symbol"],"A7")
        self.assertEqual(final["harmony_symbols"]["last_explicit_symbol"],"Dm")
        self.assertFalse(report["cadence_function_assessed"])

    def test_variable_grid_and_fail_closed(self):
        from test_musical_review import VariableGridTests
        report=analyze(VariableGridTests().make_score())
        self.assertEqual([x["duration_seconds"] for x in report["sections"]],[4,3])
        self.assertEqual(analyze(ABC.replace("F8B8|","F8{a}B8|",1))["status"],"unassessable")
        self.assertEqual(analyze(ABC.replace("F8B8|","F8B4|",1))["status"],"invalid")
        with patch("yue2_music_director.composer_craft.LIMITS",{"bars":1,"sections":128,"attacks":20000}):
            self.assertEqual(analyze(ABC)["status"],"unassessable")

    def test_opt_in_cli_preserves_old_review_and_source(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            root=Path(tmp)
            abc=root/"score.abc"; abc.write_text(ABC,encoding="utf-8")
            words=root/"words.txt"; words.write_text(LYRICS,encoding="utf-8")
            out=root/"review.json"
            args=["score-review",str(abc),"--lyrics",str(words),"--out",str(out),"--craft"]
            original=abc.read_bytes()
            self.assertEqual(main(args),0)
            report=json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["review"],review_score(ABC,LYRICS))
            self.assertEqual(report["craft"]["status"],"measured")
            self.assertEqual(main(args),2)
            self.assertEqual(abc.read_bytes(),original)
            client.assert_not_called()
