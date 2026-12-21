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


if __name__ == "__main__":
    unittest.main()
