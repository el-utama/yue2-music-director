import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from yue2_music_director import phonetic_lyrics as ph
from yue2_music_director.cli import main

ROOT=Path(__file__).resolve().parents[1]
DICT=ROOT/"data/pronunciation/cmudict"


class PhoneticLyricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lexicon=ph.load(DICT)

    def test_pinned_real_dictionary(self):
        self.assertEqual(len(self.lexicon),126052)
        self.assertEqual(self.lexicon["night"],(("N","AY1","T"),))
        self.assertEqual(len(self.lexicon["read"]),2)
        self.assertEqual(len(self.lexicon["fire"]),2)
        print("CMUDICT PINNED INVENTORY:",len(self.lexicon),"words")

    def test_frozen_lexical_diagnostics(self):
        cases=[
            ("night","light","all_variants_match"),
            ("blue","through","all_variants_match"),
            ("love","move","no_exact_tail_match"),
            ("read","lead","variant_dependent_match"),
            ("night","night","same_word"),
            ("hmm","night","unknown"),
            ("zzzzunknownword","night","unknown"),
            ("rough","tough","all_variants_match"),
            ("though","rough","no_exact_tail_match"),
        ]
        for a,b,expected in cases:
            with self.subTest(a=a,b=b):
                self.assertEqual(ph.rhyme(ph.word_evidence(a,self.lexicon),ph.word_evidence(b,self.lexicon)),expected)
        self.assertEqual(ph.word_evidence("beautiful",self.lexicon)["variants"][0]["lexical_stress"],"100")
        self.assertEqual(ph.word_evidence("fire",self.lexicon)["syllable_range"],[1,2])
        self.assertEqual(ph.word_evidence("hmm",self.lexicon)["syllable_range"],None)
        print("PHONETIC DIAGNOSTICS:",len(cases),"rhyme cases plus 3 stress/syllable checks")

    def test_line_evidence_and_abstention(self):
        lyrics="[Verse]\n(Guitar)\nBeautiful night\nThrough the light\nUnknown zzzzunknownword\n[Chorus]\nFire"
        result=ph.analyze(lyrics,"en",self.lexicon)
        self.assertEqual(result["sections"][0]["lines"][0]["line"],2)
        self.assertEqual(result["sections"][0]["lines"][0]["syllable_range"],[4,4])
        self.assertIsNone(result["sections"][0]["lines"][2]["syllable_range"])
        self.assertEqual(result["sections"][0]["end_rhyme_pairs"][0]["status"],"all_variants_match")
        self.assertEqual(result["sections"][1]["lines"][0]["syllable_range"],[1,2])
        self.assertFalse(result["word_note_alignment_assessed"])
        self.assertEqual(ph.analyze("[Verse]\nAku pulang","id",{})["status"],"unsupported_language")

    def test_hash_guard_cli_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch("yue2_music_director.cli.Client") as client:
            p=Path(tmp)
            (p/"cmudict.dict").write_text("night N AY1 T",encoding="ascii")
            with self.assertRaisesRegex(ValueError,"checksum"):
                ph.load(p)
            lyrics=p/"lyrics.txt"
            lyrics.write_text("[Verse]\nNight\nLight",encoding="utf-8")
            out=p/"report.json"
            args=["phonetic-lyrics","--lyrics",str(lyrics),"--language","en","--dictionary-dir",str(DICT),"--out",str(out)]
            self.assertEqual(main(args),0)
            saved=out.read_bytes()
            self.assertEqual(json.loads(saved)["schema"],ph.SCHEMA)
            self.assertEqual(main(args),2)
            self.assertEqual(out.read_bytes(),saved)
            client.assert_not_called()
