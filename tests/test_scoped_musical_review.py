import tempfile
import unittest
from pathlib import Path

from test_musical_review import HEADER, group
from yue2_music_director import autonomous as au, artist_run as ar, creative_core as cc
from yue2_music_director import chorus_review as ch, first_line_comparison as fl
from yue2_music_director.creative_provider import role_schema


LYRICS = "[Verse]\nOne line\n[Chorus]\nCome home\n[Final Chorus]\nCome home"
SCORE = HEADER + group("verse", "D8E8|", "Z|") + group("chorus", "F8z8|", "Z|") + group("final chorus", "F8z8|", "Z|")
MUSIC = {"title": "Home", "style": "English folk, female vocal",
         "concept": "Home", "emotional_arc": "Resolve",
         "performance": "Opening: direct_vocal\nVocal: female\nNarrator: first person\nRepeat the hook"}
PAIR = {"sections": ["chorus#1", "chorus#2"], "rationale": "The brief explicitly repeats the hook."}


class Provider:
    def __init__(self, approve):
        self.approve = approve
        self.calls = []

    def identity(self):
        return {"model": "fixture"}

    def complete(self, role, prompt, data):
        self.calls.append(role)
        if role == "composer":
            return MUSIC
        if role == "lyricist":
            return {"lyrics": LYRICS}
        assert role == "reviewer"
        assert "chorus_repeats" in role_schema(role, data)["properties"]
        return {"decision": "retain", "rationale": "Review", "chorus_repeats": [PAIR] if self.approve else []}


class ScopedChorusTests(unittest.TestCase):
    def test_editorial_to_score_gate_and_retained_receipts(self):
        for approved in (True, False):
            with self.subTest(approved=approved), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                provider = Provider(approved)
                request = "Repeat the chorus melody exactly" if approved else "Change the final chorus melody"
                args = (root, provider, request, "en", 90)
                kwargs = dict(direction_guidance=True, timing_guidance=True, structured_direction=True, scoped_chorus_review=True)
                result = cc.prepare(*args, **kwargs)
                self.assertEqual(cc.prepare(*args, **kwargs), result)
                self.assertEqual(provider.calls, ["composer", "lyricist", "reviewer"])
                identity = {"production_policy": au.POLICY, "language": "en", "duration_seconds": 90}
                brief, intent = au.make_inputs(result, identity)
                decision = ar.evaluate_plan(SCORE, brief, intent)
                self.assertEqual(decision["decision"], "retain" if approved else "stop", decision)
                self.assertFalse(decision["score_review"]["hard_violations"])
                if approved:
                    # An independent hard gate still stops synthesis.
                    self.assertEqual(ar.evaluate_plan(SCORE, {**brief, "duration_seconds": 1}, intent)["decision"], "stop")
                    _, legacy = au.make_inputs(result, {**identity, "production_policy": au.cd.STRUCTURED_POLICY})
                    self.assertEqual(legacy["retain_soft_flags"], {})
                    self.assertEqual(ar.evaluate_plan(SCORE, brief, legacy)["decision"], "stop")

    def test_only_exact_eligible_pair(self):
        self.assertEqual(ch.candidate_pairs(LYRICS), [["chorus#1", "chorus#2"]])
        for bad in ([PAIR, PAIR], [{**PAIR, "sections": ["chorus#2", "chorus#3"]}],
                    [{**PAIR, "rationale": ""}]):
            with self.assertRaises(ValueError):
                ch.approval_flags({"decision": "retain", "chorus_repeats": bad}, LYRICS)
        self.assertEqual(ch.approval_flags({"decision": "retain", "rationale": "generic"}, LYRICS), {})
        with self.assertRaises(ValueError):
            ch.approval_flags({"decision": "stop", "chorus_repeats": [PAIR]}, LYRICS)
        lyrics = LYRICS + "\n[Chorus]\nCome home"
        score = SCORE + group("chorus", "F8z8|", "Z|")
        result = {"composition": MUSIC, "lyrics": lyrics,
                  "review": {"decision": "retain", "chorus_repeats": [PAIR]}}
        brief, intent = au.make_inputs(result, {"production_policy": au.POLICY, "language": "en", "duration_seconds": 90})
        decision = ar.evaluate_plan(score, brief, intent)
        self.assertEqual(decision["decision"], "stop", decision)
        self.assertEqual([d["decision"] for d in decision["soft_decisions"] if d["flag"]["code"] == "identical_repeated_chorus"], ["retain", "stop"])


class PhraseEvidenceTests(unittest.TestCase):
    def test_section_upper_bound_and_severe_density(self):
        score = HEADER + group("verse", "D8E4z4|", "Z|")
        for phrases, severe in ((("One", "Two"), False), (("word " * 18, "word " * 18), True)):
            brief = {"lyrics": "[Verse]\n" + "\n".join(phrases), "language": "en"}
            from yue2_music_director.musical_review import review_score
            report = review_score(score, brief["lyrics"])
            evidence = fl.phrase_evidence(brief, report, phrases)
            self.assertEqual(evidence["verse_duration_seconds"], 2)
            self.assertEqual(evidence["verse_vocal_attacks"], 2)
            self.assertEqual(evidence["verse_notated_rest_spans"], 1)
            self.assertEqual(evidence["severe_density_mismatch"], severe)
            other = fl.phrase_evidence({**brief, "language": "id"}, report, phrases)
            self.assertIsNone(other["verse_rough_english_syllables"])
            self.assertFalse(other["severe_density_mismatch"])
