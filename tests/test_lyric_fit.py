import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import lyric_fit
from yue2_music_director.cli import main
from yue2_music_director.phonetic_lyrics import load

ROOT = Path(__file__).resolve().parents[1]
DICT = ROOT / "data/pronunciation/cmudict"
HEADER = ('X:1\nT:\nM:2/4\nL:1/32\nQ:1/4=60\n'
          'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
          'V: Ins clef=treble name="Ins Melody" snm="Inst."\nK:Dm\n')


def group(name, vocal, ins):
    return f'% {name}\nV: Vocal\n{vocal}\nV: Ins\n{ins}\n'


ABC = HEADER + group("verse", '"Dm"D16|', "A16|") + group("chorus", '"Dm"F8A8|', "D16|")
LYRICS = "[Verse]\nBeautiful night\n[Chorus]\nOne light"


class LyricFitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon = load(DICT)

    def preview(self, abc=ABC, lyrics=LYRICS, target="verse#1", language="en"):
        return lyric_fit.preview(abc, lyrics, language, target, self.lexicon)

    def test_bounded_proposal_and_frozen_baseline(self):
        r = self.preview()
        self.assertEqual(r["status"], "candidate_available", r)
        self.assertEqual(r["baseline"]["dictionary_syllable_range"], [4, 4])
        self.assertEqual(r["baseline"]["attacks"], 1)
        self.assertEqual(r["candidate"]["attacks"], 2)
        self.assertEqual(r["baseline"]["attack_shortfall_under_hypothesis"], 3)
        self.assertEqual(r["candidate"]["attack_shortfall_under_hypothesis"], 2)
        self.assertEqual(r["candidate_abc"], ABC.replace('"Dm"D16|', '"Dm"D8D8|', 1))
        self.assertEqual(r["baseline"]["sounding_note_units"], r["candidate"]["sounding_note_units"])
        self.assertFalse(r["render_authorized"])
        self.assertFalse(r["word_note_alignment_assessed"])
        self.assertFalse(r["musical_stress_assessed"])

    def test_no_proposal_and_abstentions(self):
        cases = [
            (ABC, "[Verse]\nNight\n[Chorus]\nOne light", "verse#1", "en", "no_minimum_attack_shortfall"),
            (ABC, LYRICS, "chorus#1", "en", "no_minimum_attack_shortfall"),
            (ABC, LYRICS, "verse#2", "en", "unknown_target_section"),
            (ABC, LYRICS, "verse#1", "id", "unsupported_language"),
            (ABC, LYRICS.replace("Beautiful", "zzzzunknownword"), "verse#1", "en", "unknown_syllable_range"),
            (ABC, LYRICS.replace("[Chorus]", "[Bridge]"), "verse#1", "en", "lyric_section_mismatch"),
            (ABC.replace('"Dm"D16|','"Dm"^D16|'), LYRICS, "verse#1", "en", "no_supported_equal_subdivision"),
            (ABC.replace('"Dm"D16|','"Dm"Z|'), LYRICS, "verse#1", "en", None),
        ]
        # A whole-bar rest with a chord is invalid and must never create a candidate.
        for abc, lyrics, target, lang, reason in cases:
            with self.subTest(reason=reason):
                r = self.preview(abc, lyrics, target, lang)
                self.assertIsNone(r["candidate_abc"])
                if reason is not None:
                    self.assertEqual(r["reason"], reason)

    def test_ties_and_repeated_occurrence(self):
        tied = HEADER + group("verse", "D16-|", "Z|") + group("chorus", "D16|", "Z|")
        self.assertEqual(self.preview(tied)["reason"], "boundary_crossing_tie")
        same = HEADER + group("verse", "D16|", "Z|") + group("verse", "E16|", "Z|")
        r = self.preview(same, "[Verse]\nNight\n[Verse]\nBeautiful night", "verse#2")
        self.assertEqual(r["candidate_abc"], same.replace("E16|", "E8E8|", 1))
        internal = HEADER + group("verse", "D8-D8|", "Z|") + group("chorus", "F8A8|", "Z|")
        r = self.preview(internal)
        self.assertEqual(r["baseline"]["attacks"], 1)
        self.assertEqual(r["reason"], "no_supported_equal_subdivision")

    def test_cli_immutable_inputs_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            root = Path(tmp)
            score, lyrics, out = root/"score.abc", root/"lyrics.txt", root/"fit.json"
            score.write_bytes(ABC.encode())
            lyrics.write_bytes(LYRICS.encode())
            args = ["lyric-fit-preview", str(score), "--lyrics", str(lyrics),
                    "--language", "en", "--section", "verse#1",
                    "--dictionary-dir", str(DICT), "--out", str(out)]
            self.assertEqual(main(args), 0)
            raw = out.read_bytes()
            self.assertEqual(json.loads(raw)["status"], "candidate_available")
            self.assertEqual(main(args), 2)
            self.assertEqual(out.read_bytes(), raw)
            self.assertEqual(score.read_bytes(), ABC.encode())
            self.assertEqual(lyrics.read_bytes(), LYRICS.encode())
            client.assert_not_called()
