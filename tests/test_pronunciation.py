import hashlib
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import pronunciation as p


FIXTURE = b"""music M Y UW1 Z IH0 K
above AH0 B AH1 V
read R EH1 D
read(2) R IY1 D
red R EH1 D
night N AY1 T
light L AY1 T
love L AH1 V
blue B L UW1
blew B L UW1
shh SH
the DH AH0
the(2) DH AH1 # alternate
secondary S EH2 K AH0 N D EH1 R IY0
onlysecondary OW2 N L IY0
"""


class PronunciationTests(unittest.TestCase):
    def setUp(self):
        self.entries = p._parse(FIXTURE)

    def test_benchmark(self):
        report = p.benchmark(self.entries)
        self.assertEqual(report["matched"], report["total"])
        self.assertEqual(report["total"], 11)

    def test_variant_evidence(self):
        result = p.lookup(self.entries, "READ", language="en")
        self.assertTrue(result["ambiguous_variants"])
        self.assertEqual([v["label"] for v in result["variants"]], ["read", "read(2)"])
        self.assertEqual([v["rhyme_tail"] for v in result["variants"]], [["EH", "D"], ["IY", "D"]])
        result = p.lookup(self.entries, "secondary", language="en")["variants"][0]
        self.assertEqual(result["lexical_stress"], [2, 0, 1, 0])
        self.assertEqual(result["syllable_nuclei"], 4)
        self.assertEqual(result["rhyme_tail"], ["EH", "R", "IY"])
        self.assertEqual(p.lookup(self.entries, "onlysecondary", language="en")["variants"][0]["rhyme_tail"], ["OW", "N", "L", "IY"])

    def test_missing_and_unstressed(self):
        for token, lang, reason in (("notaword", "en", "unknown_word"),
                                    ("music", "id", "unsupported_language"),
                                    ("two words", "en", "unsupported_token"),
                                    ("café", "en", "unsupported_token")):
            r = p.lookup(self.entries, token, language=lang)
            self.assertEqual((r["status"], r["reason"], r["variants"]), ("unassessable", reason, []))
        self.assertEqual(p.lookup(self.entries, "shh", language="en")["variants"][0]["syllable_nuclei"], 0)
        self.assertEqual(p.rhyme(self.entries, "the", "night", language="en")["status"], "variant_dependent")
        self.assertEqual(p.rhyme(self.entries, "missing", "night", language="en")["reason"], "missing_lexical_evidence")

    def test_rhyme_pairs_are_not_collapsed(self):
        result = p.rhyme(self.entries, "read", "red", language="en")
        self.assertEqual(result["status"], "variant_dependent")
        self.assertEqual([x["outcome"] for x in result["pairs"]], ["homophone", "tail_mismatch"])
        self.assertEqual(p.rhyme(self.entries, "read", "READ", language="en")["pairs"], [])

    def test_invalid_entries(self):
        for data in (b"", b"x", b"x BAD", b"x AH", b"x AH1\nx AH0", b"x(0) AH1", b"\xff"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                p._parse(data)

    def test_pinned_loader_and_cli(self):
        digest = hashlib.sha1(b"blob " + str(len(FIXTURE)).encode() + b"\0" + FIXTURE).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cmudict.dict"
            path.write_bytes(FIXTURE)
            with self.assertRaises(ValueError):
                p.load_dictionary(path)
            with patch.object(p, "SOURCE_SIZE", len(FIXTURE)), patch.object(p, "SOURCE_BLOB", digest):
                self.assertEqual(p.load_dictionary(path), self.entries)
                out = StringIO()
                with patch("sys.argv", ["pronunciation", "--dictionary", str(path), "--language", "en", "--benchmark"]), redirect_stdout(out):
                    self.assertEqual(p.main(), 0)
                self.assertEqual(json.loads(out.getvalue())["evidence"]["matched"], 11)
                path.write_bytes(FIXTURE.replace(b"music", b"musia"))
                with self.assertRaisesRegex(ValueError, "SHA-1"):
                    p.load_dictionary(path)
                path.write_bytes(FIXTURE + b"x")
                with self.assertRaisesRegex(ValueError, "length"):
                    p.load_dictionary(path)


if __name__ == "__main__":
    unittest.main()
