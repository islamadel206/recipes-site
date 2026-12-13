import unittest
from timestamp_alignment import parse_vtt

class TimestampCaptionTests(unittest.TestCase):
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

    def test_vtt_markup_is_removed(self):
        vtt = """WEBVTT

00:00:03.000 --> 00:00:04.000
<c>نضيف <b>الملح</b></c>
"""
        segments = parse_vtt(vtt)
        self.assertEqual(segments[0]["text"], "نضيف الملح")

if __name__ == "__main__":
    unittest.main()
