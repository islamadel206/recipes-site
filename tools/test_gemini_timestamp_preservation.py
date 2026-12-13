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


if __name__ == "__main__":
    unittest.main()
