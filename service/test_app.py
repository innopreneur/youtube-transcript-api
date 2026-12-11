from unittest import TestCase
from unittest.mock import patch

from requests import Timeout

from app import app
from youtube_transcript_api import (
    FetchedTranscript,
    FetchedTranscriptSnippet,
    IpBlocked,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
    YouTubeDataUnparsable,
)


class TranscriptServiceTests(TestCase):
    video_id = "GJLlxj_dtq8"

    def setUp(self):
        self.client = app.test_client()
        self.path = f"/transcripts/{self.video_id}"

    @patch.object(YouTubeTranscriptApi, "fetch")
    def test_health_and_invalid_inputs_do_not_contact_youtube(self, fetch):
        self.assertEqual(self.client.get("/health").json, {"status": "ok"})
        self.assertEqual(self.client.get("/transcripts/short").status_code, 400)
        self.assertEqual(self.client.get(self.path + "?language=").status_code, 400)
        fetch.assert_not_called()

    @patch.object(YouTubeTranscriptApi, "fetch")
    def test_timestamped_response_and_language_order(self, fetch):
        fetch.return_value = FetchedTranscript(
            snippets=[FetchedTranscriptSnippet("hello", 2.5, 1.0)],
            video_id=self.video_id,
            language="English",
            language_code="en",
            is_generated=True,
        )
        for query, languages in [
            ("", ["en"]),
            ("?language=de&language=en", ["de", "en"]),
        ]:
            with self.subTest(query=query):
                response = self.client.get(self.path + query)
                self.assertEqual(response.status_code, 200)
                fetch.assert_called_with(self.video_id, languages=languages)
                self.assertEqual(
                    response.json,
                    {
                        "video_id": self.video_id,
                        "language": "English",
                        "language_code": "en",
                        "is_generated": True,
                        "segments": [{"text": "hello", "start": 2.5, "duration": 1.0}],
                    },
                )

    @patch.object(YouTubeTranscriptApi, "fetch")
    def test_workers_can_distinguish_missing_captions_from_upstream_failures(
        self, fetch
    ):
        for error, status, code in [
            (TranscriptsDisabled(self.video_id), 404, "TranscriptsDisabled"),
            (IpBlocked(self.video_id), 503, "IpBlocked"),
            (Timeout(), 504, "UpstreamTimeout"),
            (YouTubeDataUnparsable(self.video_id), 502, "YouTubeDataUnparsable"),
        ]:
            with self.subTest(code=code):
                fetch.side_effect = error
                response = self.client.get(self.path)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json, {"error": code})
