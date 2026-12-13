import unittest

from backfill_timestamps import apply_gemini


class GeminiVideoTimestampTests(unittest.TestCase):
    def test_direct_gemini_seconds_are_preserved_with_evidence(self):
        recipe = {
            "ingredients": [{"name": "بقسماط"}],
            "steps": [{"text": "اخلط خلطة البانيه"}],
        }
        result = {
            "ingredients": [{"i": 0, "start_seconds": 80, "source_evidence": "كوباية ونص بقسماط ناعم"}],
            "steps": [{"i": 0, "start_seconds": 80, "source_evidence": "وحطيت المكونات كلها عليهم"}],
        }
        updated, stats = apply_gemini(recipe, result)
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 80)
        self.assertEqual(updated["ingredients"][0]["timestamp_source"], "gemini_video")
        self.assertEqual(updated["steps"][0]["start_seconds"], 80)
        self.assertEqual(updated["steps"][0]["timestamp_source"], "gemini_video")
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])

    def test_step_timestamps_must_not_move_backwards(self):
        recipe = {
            "ingredients": [{"name": "مكون"}],
            "steps": [{"text": "الأولى"}, {"text": "الثانية"}],
        }
        result = {
            "ingredients": [{"i": 0, "start_seconds": 10, "source_evidence": "مكون"}],
            "steps": [
                {"i": 0, "start_seconds": 50, "source_evidence": "الخطوة الأولى"},
                {"i": 1, "start_seconds": 40, "source_evidence": "الخطوة الثانية"},
            ],
        }
        updated, stats = apply_gemini(recipe, result)
        self.assertEqual(updated["steps"][0]["start_seconds"], 50)
        self.assertNotIn("start_seconds", updated["steps"][1])
        self.assertEqual(stats["steps_rejected_out_of_order"], [1])
        self.assertEqual(stats["unmatched_steps"], [1])

    def test_missing_evidence_is_not_accepted(self):
        recipe = {"ingredients": [{"name": "مكون"}], "steps": [{"text": "خطوة"}]}
        result = {
            "ingredients": [{"i": 0, "start_seconds": 30, "source_evidence": ""}],
            "steps": [{"i": 0, "start_seconds": 40, "source_evidence": "بدأ تنفيذ الخطوة"}],
        }
        updated, stats = apply_gemini(recipe, result)
        self.assertNotIn("start_seconds", updated["ingredients"][0])
        self.assertEqual(stats["unmatched_ingredients"], [0])


if __name__ == "__main__":
    unittest.main()


    def test_existing_gemini_timing_is_not_overwritten_by_reanalysis(self):
        recipe = {
            "ingredients": [{
                "name": "بقسماط ناعم", "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "كوباية ونص بقسماط ناعم"
            }],
            "steps": [{
                "text": "اخلط مكونات خلطة البانيه", "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "وحطيت المكونات كلها عليهم"
            }]
        }
        result = {
            "ingredients": [{"i": 0, "start_seconds": 119, "source_evidence": "كوباية ونص بقسماط ناعم"}],
            "steps": [{"i": 0, "start_seconds": 118, "source_evidence": "وحطيت المكونات كلها عليهم"}]
        }
        updated, stats = apply_gemini(recipe, result)
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 80)
        self.assertEqual(updated["steps"][0]["start_seconds"], 80)
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])

    def test_caption_pass_keeps_existing_gemini_when_no_caption_matches(self):
        from backfill_timestamps import apply
        recipe = {
            "ingredients": [{
                "name": "بقسماط ناعم", "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "كوباية ونص بقسماط ناعم"
            }],
            "steps": [{
                "text": "اخلط خلطة البانيه", "start_seconds": 80,
                "timestamp_source": "gemini_video",
                "source_evidence": "وحطيت المكونات كلها عليهم"
            }]
        }
        updated, stats = apply(recipe, {"ingredients": [], "steps": []}, [])
        self.assertEqual(updated["ingredients"][0]["start_seconds"], 80)
        self.assertEqual(updated["steps"][0]["start_seconds"], 80)
        self.assertEqual(stats["unmatched_ingredients"], [])
        self.assertEqual(stats["unmatched_steps"], [])
