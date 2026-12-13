import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from timestamp_alignment import parse_vtt, parse_time, _jsonrpc_result, _normalize_structured_segments, _find_segment_payload, fetch_local_caption_file, _video_id_from_url

class TimestampCaptionTests(unittest.TestCase):

    def test_youtube_video_id_is_read_from_watch_and_short_urls(self):
        video_id = "skYgLpohgW8"
        self.assertEqual(_video_id_from_url("https://www.youtube.com/watch?v=" + video_id), video_id)
        self.assertEqual(_video_id_from_url("https://youtu.be/" + video_id), video_id)

    def test_vtt_without_hour_field_is_supported(self):
        self.assertEqual(parse_time("01:20.500"), 80.5)
        self.assertEqual(parse_time("01:20"), 80)

    def test_srt_without_milliseconds_is_supported(self):
        self.assertEqual(parse_time("00:01:20"), 80)

    def test_uploaded_caption_file_is_selected_by_video_id(self):
        video_id = "skYgLpohgW8"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            captions = root / "captions"
            captions.mkdir()
            (captions / (video_id + ".srt")).write_text(
                "1\n00:01:20,000 --> 00:01:21,000\nنضيف البقسماط\n",
                encoding="utf-8"
            )
            with patch("timestamp_alignment.ROOT", root):
                result = fetch_local_caption_file("https://www.youtube.com/watch?v=" + video_id)
        self.assertEqual(result["provider"], "uploaded_caption_file")
        self.assertEqual(result["segments"][0]["start_seconds"], 80)
        self.assertEqual(result["segments"][0]["text"], "نضيف البقسماط")

    def test_caption_start_is_converted_to_seek_second(self):
        vtt = """WEBVTT

00:01:20.500 --> 00:01:22.100
بقسماط ناعم

00:02:05.000 --> 00:02:07.000
نضيف الدقيق
"""
        segments = parse_vtt(vtt)
        self.assertEqual(segments[0]["start_seconds"], 80)
        self.assertEqual(segments[0]["start_exact"], 80.5)
        self.assertEqual(segments[0]["text"], "بقسماط ناعم")
        self.assertEqual(segments[1]["start_seconds"], 125)
        self.assertEqual([item["id"] for item in segments], [0, 1])

    def test_srt_comma_milliseconds_are_supported(self):
        srt = """1
00:00:03,250 --> 00:00:04,000
نضيف الملح
"""
        segments = parse_vtt(srt)
        self.assertEqual(segments[0]["start_seconds"], 3)
        self.assertEqual(segments[0]["start_exact"], 3.25)

    def test_vtt_markup_is_removed(self):
        vtt = """WEBVTT

00:00:03.000 --> 00:00:04.000
<c>نضيف <b>الملح</b></c>
"""
        segments = parse_vtt(vtt)
        self.assertEqual(segments[0]["text"], "نضيف الملح")


    def test_structured_segment_seconds_are_preserved(self):
        payload = {
            "language_code":"ar",
            "segments":[
                {"text":"نضيف البقسماط","start":80.7,"duration":1.2},
                {"text":"نضيف الدقيق","start_ms":122400,"duration":900}
            ]
        }
        segments = _normalize_structured_segments(payload)
        self.assertEqual(segments[0]["start_seconds"], 80)
        self.assertEqual(segments[0]["start_exact"], 80.7)
        self.assertEqual(segments[1]["start_seconds"], 122)
        self.assertEqual(_find_segment_payload({"structuredContent":payload}), payload)

    def test_jsonrpc_response_text_is_extracted(self):
        response = SimpleNamespace(
            headers={"content-type":"application/json"},
            text="",
            raise_for_status=lambda: None,
            json=lambda: {"result":{"content":[{"type":"text","text":"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nنضيف الملح"}]}}
        )
        self.assertIn("WEBVTT", _jsonrpc_result(response))

    def test_published_coating_timestamps_follow_timed_transcript_markers(self):
        root = Path(__file__).resolve().parent.parent
        data = json.loads((root / "data" / "recipes.json").read_text(encoding="utf-8"))
        recipes = {recipe["id"]: recipe for recipe in data["recipes"]}

        pane = recipes["crispy-chicken-pane"]
        pane_coating = [item for item in pane["ingredients"] if item.get("group") == "التغليف"]
        self.assertEqual([item["start_seconds"] for item in pane_coating], [78, 78, 78, 78, 78, 78, 78, 94])
        self.assertTrue(all(item["timestamp_source"] == "vidiq_transcript" for item in pane_coating))
        self.assertEqual([step["start_seconds"] for step in pane["steps"][3:7]], [61, 94, 94, 112])

        strips = recipes["crispy-chicken-strips"]
        strips_coating = [item for item in strips["ingredients"] if item.get("group") == "التغليف"]
        self.assertEqual([item["start_seconds"] for item in strips_coating], [64, 80, 80, 80, 80, 80, 80, 97])
        self.assertTrue(all(item["timestamp_source"] == "vidiq_transcript" for item in strips_coating))
        egg_items = [item for item in strips["ingredients"] if item.get("group") == "خليط البيض"]
        self.assertEqual([item["start_seconds"] for item in egg_items], [97, 97])
        self.assertEqual([step["start_seconds"] for step in strips["steps"][2:9]], [64, 64, 97, 113, 113, 130, 147])
        self.assertTrue(strips["steps"][2]["timestamp_review_required"])
        for recipe in (pane, strips):
            times = [step["start_seconds"] for step in recipe["steps"]]
            self.assertEqual(times, sorted(times))

    def test_only_direct_transcript_or_manual_times_are_shown_without_global_offset(self):
        root = Path(__file__).resolve().parent.parent
        source = (root / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("SEEK_LEAD_SECONDS", source)
        self.assertNotIn("sourceAt -", source)
        self.assertIn('["youtube_caption","vidiq_transcript","manual_verified"].includes(item.timestamp_source)', source)
        self.assertIn("item.timestamp_review_required !== true", source)
        self.assertIn("const at = verified ? videoSeconds(item.start_seconds) : null;", source)
        self.assertIn('const detail = seekButton(recipe,item,"شوف الكمية")', source)
        self.assertIn('const link = seekButton(recipe,step,"شوف الخطوة")', source)

if __name__ == "__main__":
    unittest.main()
