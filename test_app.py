import unittest
from pathlib import Path
from unittest.mock import patch

import app


class DownloadConfigurationTests(unittest.TestCase):
    def test_video_quality_limits_height(self):
        item = app.DownloadItem("https://example.com/video", "Video", "720p")
        captured = {}

        class FakeYDL:
            def __init__(self, options):
                captured.update(options)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def download(self, _urls):
                return None

        fake = type("FakeApp", (), {"video_folder": type("V", (), {"get": lambda _self: "downloads"})(), "audio_folder": None, "cancel_event": type("E", (), {"is_set": lambda _self: False})()})()
        fake._progress_hook = lambda *_args: None
        with patch.object(app, "yt_dlp", type("Y", (), {"YoutubeDL": FakeYDL})), patch.object(Path, "mkdir"):
            app.DownloaderApp._download(fake, item)
        self.assertIn("height<=720", captured["format"])
        self.assertEqual(captured["merge_output_format"], "mp4")

    def test_audio_bitrate_adds_mp3_postprocessor(self):
        item = app.DownloadItem("https://example.com/audio", "Audio", "MP3 192 kbps")
        captured = {}

        class FakeYDL:
            def __init__(self, options):
                captured.update(options)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def download(self, _urls):
                return None

        fake = type("FakeApp", (), {"video_folder": None, "audio_folder": type("V", (), {"get": lambda _self: "downloads"})(), "cancel_event": type("E", (), {"is_set": lambda _self: False})()})()
        fake._progress_hook = lambda *_args: None
        with patch.object(app, "yt_dlp", type("Y", (), {"YoutubeDL": FakeYDL})), patch.object(Path, "mkdir"):
            app.DownloaderApp._download(fake, item)
        self.assertEqual(captured["postprocessors"][0]["preferredquality"], "192")
        self.assertEqual(captured["postprocessors"][0]["preferredcodec"], "mp3")


if __name__ == "__main__":
    unittest.main()
