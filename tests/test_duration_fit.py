import unittest
from yue2_music_director.duration_fit import preview

HEADER=('X:1\nT:\nM:2/4\nL:1/32\nQ:1/4=71\n'
        'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
        'V: Ins clef=treble name="Ins Melody" snm="Inst."\nK:C\n')
# Native ABC requires paired groups of 1–4 bars per voice.
ABC=HEADER+'% verse\n'+''.join('V: Vocal\n'+'C16|'*n+'\nV: Ins\n'+'Z|'*n+'\n' for n in [4]*30+[3])
BRIEF={"lyrics":"[Verse]\nOne two","duration_seconds":195,"style":"English, folk, acoustic guitar"}
INTENT={"schema":"artist-intent-v1","route":"reviewed_native","concept":"Farewell",
        "emotional_arc":"loss to resolve","performance":"Gentle delivery",
        "section_purposes":{"verse#1":"Develop story"},"constraints":{},
        "retain_soft_flags":{},"follow_lyrics":True,
        "budget":{"score_jobs":1,"song_jobs":1,"recognition_calls":1}}


class DurationFitTests(unittest.TestCase):
    def test_small_overrun_preserves_notation(self):
        result=preview(ABC,BRIEF,INTENT)
        self.assertEqual(result["status"],"candidate_available",result)
        self.assertEqual(result["candidate_tempo_bpm"],77)
        self.assertAlmostEqual(result["original_score_seconds"],207.88732394366198)
        self.assertLessEqual(result["candidate_score_seconds"],192)
        self.assertTrue(result["notation_preserved_except_tempo"])
        self.assertFalse(result["render_authorized"])
        self.assertEqual(result["studio_calls"],0)

    def test_refuses_large_change_and_explicit_tempo(self):
        self.assertEqual(preview(ABC,{**BRIEF,"duration_seconds":170},INTENT)["status"],"not_eligible")
        self.assertEqual(preview(ABC,{**BRIEF,"style":"folk, 71 BPM"},INTENT)["status"],"artistic_review_required")
        constrained={**INTENT,"constraints":{"tempo_bpm":{"mode":"must","value":71}}}
        self.assertEqual(preview(ABC,BRIEF,constrained)["status"],"not_eligible")

    def test_refuses_other_flags_and_already_valid(self):
        self.assertEqual(preview(ABC,{**BRIEF,"duration_seconds":208},INTENT)["status"],"not_eligible")
        self.assertEqual(preview(ABC,{**BRIEF,"lyrics":"[Verse]\nOne\n[Chorus]\nTwo"},INTENT)["status"],"not_eligible")


    def test_bpm_advice_revised_only_after_exact_approval(self):
        from yue2_music_director.duration_fit import propose
        brief={**BRIEF,"style":"folk, 70 BPM"}
        intent={**INTENT,"performance":"Gentle delivery, BPM: 70"}
        result,candidate=propose(ABC,brief,intent,request="Aku pergi demi dia")
        self.assertEqual(result["status"],"artistic_review_required",result)
        self.assertEqual(result["tempo_text_fields"],{"style":[70],"performance":[70]})
        self.assertEqual(candidate["brief"]["style"],"folk, 77 BPM")
        self.assertEqual(candidate["intent"]["performance"],"Gentle delivery, BPM: 77")
        self.assertEqual(candidate["abc"],ABC.replace("Q:1/4=71","Q:1/4=77"))
        self.assertEqual(brief["style"],"folk, 70 BPM")
        self.assertFalse(result["render_authorized"])
        self.assertIsNone(propose(ABC,brief,intent,request="keep 70 BPM")[1])
        self.assertIsNone(propose(ABC,{**brief,"style":"folk, 70–75 BPM"},intent)[1])
        self.assertIsNone(propose(ABC,{**brief,"style":"folk, 72 BPM"},intent)[1])


    def test_controlled_pair_duration_margin_is_prospective_not_acoustic(self):
        from yue2_music_director.duration_fit import controlled_pair_margin
        failed=controlled_pair_margin(96,105)
        self.assertEqual(failed["status"],"margin_insufficient")
        self.assertEqual(failed["available_seconds"],9)
        self.assertEqual(failed["planning_reserve_seconds"],20)
        self.assertEqual(failed["minimum_cap_under_policy"],116)
        self.assertEqual(controlled_pair_margin(96,115)["status"],"margin_insufficient")
        self.assertEqual(controlled_pair_margin(96,116)["status"],"margin_met")
        self.assertFalse(controlled_pair_margin(230,240)["minimum_cap_supported"])
        self.assertFalse(failed["completion_guaranteed"])
        self.assertFalse(failed["render_authorized"])
        for duration,cap in ((float("nan"),105),(0,105),(True,105),(96,105.0)):
            with self.assertRaises(ValueError):
                controlled_pair_margin(duration,cap)
