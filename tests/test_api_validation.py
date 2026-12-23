import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class SearchValidationTests(unittest.TestCase):
    def test_rejects_whitespace_channel_before_youtube_request(self):
        with patch("app.main.search_channel") as mock_search_channel:
            response = TestClient(app).get(
                "/search",
                params={"channel": "   "},
            )

        self.assertEqual(response.status_code, 422)
        mock_search_channel.assert_not_called()


    def test_rejects_inverted_subscriber_range_before_youtube_request(self):
        with patch("app.main.search_channel") as mock_search_channel:
            response = TestClient(app).get(
                "/search",
                params={
                    "channel": "test",
                    "min_subs": 100,
                    "max_subs": 10,
                },
            )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json(),
            {"detail": "min_subs must be less than or equal to max_subs"},
        )
        mock_search_channel.assert_not_called()


    def test_rejects_invalid_country_before_youtube_request(self):
        with patch("app.main.search_channel") as mock_search_channel:
            response = TestClient(app).get(
                "/search",
                params={"channel": "test", "country": "USA"},
            )

        self.assertEqual(response.status_code, 422)
        mock_search_channel.assert_not_called()


if __name__ == "__main__":
    unittest.main()
