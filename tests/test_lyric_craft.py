import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yue2_music_director import autonomous as au, creative_core as cc, lyric_craft as lc, native_draft as nd
from test_autonomous import Provider


class LyricCraftTests(unittest.TestCase):
    def test_repeated_chorus_is_distinct_from_verse_development(self):
        text = "[Verse 1]\nI shut the door\nI shut the door!\n[Chorus]\nYou stay near\n[Verse 2]\nI shut the door\nWe catch the train\n[Chorus]\nYou stay near!\n[Outro]\n(instrumental)"
        report=lc.evidence(text,"en")
        v1,c1,v2,c2,out=report["sections"]
        self.assertEqual(v1["within_section_repeated_line_indices"],[1,2])
        self.assertEqual(v2["prior_verse"]["matching_line_indices"],[1])
        self.assertGreater(v2["prior_verse"]["new_distinct_word_count"],0)
        self.assertEqual(c2["prior_chorus"],{"section":"chorus#1","matching_line_indices":[1],"exact_normalized_sequence":True})
        self.assertEqual(v2["english_pronoun_token_counts"]["first_plural"],1)
        self.assertEqual(out["sung_text_lines"],0)
        self.assertFalse(report["artistic_quality_assessed"])
        self.assertFalse(report["phonetic_rhyme_assessed"])

    def test_nonenglish_does_not_claim_english_prosody(self):
        report=lc.evidence("[Verse]\nAku pulang\nAku pulang!","id")
        row=report["sections"][0]
        self.assertEqual(row["within_section_repeated_line_indices"],[1,2])
        self.assertNotIn("english_syllables",row)
        self.assertNotIn("english_pronoun_token_counts",row)

    def test_v7_review_only_and_resume_preserves_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            provider=Provider(stop=True)
            args=(repo,"craft","A quiet goodbye","en",150,"http://127.0.0.1:8791/mcp")
            with patch.object(au,"preflight_new_job"), patch.object(au,"produce",side_effect=AssertionError("editorial stop")):
                self.assertEqual(au.launch(*args,confirm=True,provider_factory=lambda:provider),2)
                root=repo/"results/autonomous/craft"
                before={p.name:p.read_bytes() for p in root.glob("*.json")}
                self.assertEqual(au.launch(*args,confirm=True,provider_factory=lambda:provider),2)
                self.assertEqual(before,{p.name:p.read_bytes() for p in root.glob("*.json")})
            self.assertEqual(provider.calls,["composer","lyricist","reviewer"])
            self.assertEqual(nd.read(root/"job.json")["production_policy"],au.POLICY)
            data=nd.read(root/"reviewer.attempt.json")["input"]["diagnostics"]
            self.assertTrue(any("lyric_craft" in row for row in data))
            self.assertNotIn("lyric_craft",nd.read(root/"composer.attempt.json")["input"])

    def test_v6_retained_review_has_no_new_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            root=repo/"results/autonomous/old"
            root.mkdir(parents=True)
            provider=Provider(stop=True)
            url="http://127.0.0.1:8791/mcp"
            identity={"schema":"autonomous-job-v1","job":"old","request":"A quiet goodbye",
                      "language":"en","duration_seconds":150,"provider":provider.identity(),
                      "studio_url":url,"production_policy":au.CHORUS_POLICY,
                      "song_form":au.COMPACT_FORM}
            nd.atomic_write(root/"job.json",identity)
            result=cc.prepare(root,provider,identity["request"],"en",150,
                              duration_guidance=True,direction_guidance=True,timing_guidance=True,
                              structured_direction=True,scoped_chorus_review=True,song_form=au.COMPACT_FORM)
            nd.atomic_write(root/"creative-result.json",result)
            before={p.name:p.read_bytes() for p in root.glob("*.json")}
            with patch.object(au,"produce",side_effect=AssertionError("editorial stop")):
                self.assertEqual(au.launch(repo,"old",identity["request"],"en",150,url,confirm=True,
                                           provider_factory=lambda:provider),2)
            self.assertEqual(provider.calls,["composer","lyricist","reviewer"])
            self.assertEqual(before,{p.name:p.read_bytes() for p in root.glob("*.json")})
