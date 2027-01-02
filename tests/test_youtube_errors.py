import json
import unittest
from unittest.mock import Mock, patch

from googleapiclient.errors import HttpError

from app.youtube import YouTubeConfigurationError, get_youtube, search_channel


class YouTubeErrorTests(unittest.TestCase):
    @patch("app.youtube.get_youtube")
    def test_reports_invalid_api_key(self, mock_get_youtube):
        response_meta = Mock(status=400, reason="Bad Request")
        mock_get_youtube.side_effect = HttpError(
            response_meta,
            b'{"error":{"message":"API key not valid."}}',
        )

        response = search_channel("test")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "Invalid YouTube API key. "
                    "Please verify YOUTUBE_API_KEY in your .env file."
                ),
            },
        )


    @patch("app.youtube.get_youtube")
    def test_reports_missing_api_key(self, mock_get_youtube):
        message = (
            "YOUTUBE_API_KEY is not set. "
            "Copy .env.example to .env and add your key."
        )
        mock_get_youtube.side_effect = YouTubeConfigurationError(message)

        response = search_channel("test")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            json.loads(response.body),
            {"success": False, "error": message},
        )

    @patch("app.youtube.get_youtube")
    def test_reports_quota_exhaustion(self, mock_get_youtube):
        response_meta = Mock(status=429, reason="Too Many Requests")
        mock_get_youtube.side_effect = HttpError(response_meta, b"{}")

        response = search_channel("test")

        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "YouTube API quota exceeded. Please try again later "
                    "or use another API key."
                ),
            },
        )

    @patch("app.youtube.get_youtube")
    def test_reports_forbidden_api_access(self, mock_get_youtube):
        response_meta = Mock(status=403, reason="Forbidden")
        mock_get_youtube.side_effect = HttpError(response_meta, b"{}")

        response = search_channel("test")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "YouTube API access was forbidden or its quota was "
                    "exceeded. Please verify your API key and quota."
                ),
            },
        )

    @patch("app.youtube.get_youtube")
    def test_reports_network_error(self, mock_get_youtube):
        mock_get_youtube.side_effect = OSError("network unavailable")

        response = search_channel("test")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "Network error contacting YouTube API. Please check "
                    "your connection and try again later."
                ),
            },
        )

    @patch("app.youtube.get_youtube")
    def test_reports_unexpected_error_safely(self, mock_get_youtube):
        mock_get_youtube.side_effect = RuntimeError("internal detail")

        response = search_channel("test")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "Unexpected error occurred while processing the request. "
                    "Please try again later."
                ),
            },
        )

    @patch("app.youtube.get_youtube")
    def test_reports_upstream_server_error(self, mock_get_youtube):
        response_meta = Mock(status=500, reason="Server Error")
        mock_get_youtube.side_effect = HttpError(response_meta, b"{}")

        response = search_channel("test")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "YouTube API request failed with status 500. "
                    "Please try again later."
                ),
            },
        )


    @patch("app.youtube.get_youtube")
    def test_reports_unknown_http_status(self, mock_get_youtube):
        response_meta = Mock(status=None, reason="Unknown")
        mock_get_youtube.side_effect = HttpError(response_meta, b"{}")

        response = search_channel("test")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "error": (
                    "YouTube API request failed with status unknown. "
                    "Please try again later."
                ),
            },
        )

    def test_blank_api_key_does_not_initialize_client(self):
        with patch.multiple("app.youtube", YOUTUBE_API_KEY="   ", _youtube=None):
            with patch("app.youtube.build") as build_client:
                response = search_channel("animation")

        self.assertEqual(response.status_code, 503)
        self.assertIn("YOUTUBE_API_KEY is not set", json.loads(response.body)["error"])
        build_client.assert_not_called()

    def test_reuses_client_initialized_with_trimmed_key(self):
        with patch.multiple("app.youtube", YOUTUBE_API_KEY=" test-key ", _youtube=None):
            with patch("app.youtube.build") as build_client:
                self.assertIs(get_youtube(), build_client.return_value)
                self.assertIs(get_youtube(), build_client.return_value)

        build_client.assert_called_once_with("youtube", "v3", developerKey="test-key")

    def test_retries_client_initialization_after_failure(self):
        client = object()
        with patch.multiple("app.youtube", YOUTUBE_API_KEY="test-key", _youtube=None):
            with patch(
                "app.youtube.build", side_effect=[OSError("temporary failure"), client]
            ) as build_client:
                with self.assertRaises(OSError):
                    get_youtube()

                self.assertIs(get_youtube(), client)
                self.assertIs(get_youtube(), client)

        self.assertEqual(build_client.call_count, 2)


if __name__ == "__main__":
    unittest.main()
