import unittest

from backfill_timestamps import apply, apply_gemini


class GeminiTimestampPreservationTests(unittest.TestCase):
    def setUp(self):
        self.recipe = {
            "ingredients": [{
                "name": "بقسماط ناعم",
                "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "كوباية ونص بقسماط ناعم"
            }],
            "steps": [{
                "text": "اخلط مكونات خلطة البانيه",
                "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "وحطيت المكونات كلها عليهم"
            }]
        }

    def test_existing_gemini_timing_is_not_overwritten_by_reanalysis(self):
        result = {
            "ingredients": [{"i": 0, "start_seconds": 119, "source_evidence": "كوباية ونص بقسماط ناعم"}],
            "steps": [{"i": 0, "start_seconds": 118, "source_evidence": "وحطيت المكونات كلها عليهم"}]
        }
        updated, stats = apply_gemini(self.recipe, result)
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 80)
        self.assertEqual(updated["steps"][0]["start_seconds"], 80)
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])

    def test_caption_pass_keeps_existing_gemini_when_no_caption_matches(self):
        updated, stats = apply(self.recipe, {"ingredients": [], "steps": []}, [])
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 80)
        self.assertEqual(updated["steps"][0]["start_seconds"], 80)
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])

    def test_caption_pass_keeps_existing_youtube_caption_when_no_new_cues(self):
        recipe = {
            "ingredients": [{
                "name": "دقيق",
                "start_seconds": 64,
                "timestamp_source": "youtube_caption",
                "source_evidence": "جبت طبقين حطيت في طبق كوباية دقيق"
            }],
            "steps": [{
                "text": "اخلط خليط التغليف",
                "start_seconds": 97,
                "timestamp_source": "youtube_caption",
                "source_evidence": "قلبت الخلطة دي كويس"
            }]
        }
        updated, stats = apply(recipe, {"ingredients": [], "steps": []}, [])
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 64)
        self.assertEqual(updated["steps"][0]["start_seconds"], 97)
        self.assertEqual(updated["ingredients"][0]["timestamp_source"], "youtube_caption")
        self.assertEqual(updated["steps"][0]["timestamp_source"], "youtube_caption")
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])

    def test_caption_pass_keeps_existing_vidiq_transcript_when_no_new_cues(self):
        recipe = {
            "ingredients": [{
                "name": "نشا",
                "start_seconds": 78,
                "timestamp_source": "vidiq_transcript",
                "source_evidence": "وربع كوباية نشا عشان تزود القرمشة"
            }],
            "steps": [{
                "text": "اخلط خليط التغليف",
                "start_seconds": 94,
                "timestamp_source": "vidiq_transcript",
                "source_evidence": "قلبت كل ده كويس في بعضه"
            }]
        }
        updated, stats = apply(recipe, {"ingredients": [], "steps": []}, [])
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 78)
        self.assertEqual(updated["steps"][0]["start_seconds"], 94)
        self.assertEqual(updated["ingredients"][0]["timestamp_source"], "vidiq_transcript")
        self.assertEqual(updated["steps"][0]["timestamp_source"], "vidiq_transcript")
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])


if __name__ == "__main__":
    unittest.main()
