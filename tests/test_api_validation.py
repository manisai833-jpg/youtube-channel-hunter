import unittest
from unittest.mock import patch

from fastapi.responses import JSONResponse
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

    def test_forwards_valid_search_filters_and_trims_channel(self):
        result = {"total_results": 0, "returned_results": 0, "channels": []}
        with patch("app.main.search_channel", return_value=result) as search:
            response = TestClient(app).get(
                "/search",
                params={
                    "channel": "  animation  ",
                    "min_subs": 1000,
                    "max_subs": 10000,
                    "sort": "views_desc",
                    "limit": 5,
                    "country": "IN",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), result)
        search.assert_called_once_with(
            "animation", 1000, 10000, "views_desc", 5, "IN"
        )

    def test_rejects_out_of_range_limits_before_youtube_request(self):
        with TestClient(app) as client:
            for limit in (0, 51):
                with self.subTest(limit=limit):
                    with patch("app.main.search_channel") as search:
                        response = client.get(
                            "/search", params={"channel": "animation", "limit": limit}
                        )

                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["detail"][0]["loc"], ["query", "limit"])
                    search.assert_not_called()

    def test_uses_search_defaults_when_filters_are_omitted(self):
        with TestClient(app) as client:
            with patch("app.main.search_channel", return_value={}) as search:
                response = client.get("/search", params={"channel": "animation"})

        self.assertEqual(response.status_code, 200)
        search.assert_called_once_with(
            "animation", 0, 999999999999, "subscribers_desc", 25, None
        )

    def test_preserves_quota_error_status_and_body(self):
        payload = {"success": False, "error": "YouTube API quota exceeded."}
        quota_error = JSONResponse(status_code=429, content=payload)
        with TestClient(app) as client:
            with patch("app.main.search_channel", return_value=quota_error):
                response = client.get("/search", params={"channel": "animation"})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json(), payload)

    def test_rejects_unsupported_sort_before_youtube_request(self):
        with TestClient(app) as client:
            with patch("app.main.search_channel") as search:
                response = client.get(
                    "/search",
                    params={"channel": "animation", "sort": "views"},
                )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["query", "sort"])
        search.assert_not_called()

    def test_requires_channel_before_youtube_request(self):
        with TestClient(app) as client:
            with patch("app.main.search_channel") as search:
                response = client.get("/search")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["query", "channel"])
        search.assert_not_called()

    def test_enforces_channel_length_limit_before_youtube_request(self):
        with TestClient(app) as client:
            with patch("app.main.search_channel", return_value={}) as search:
                accepted = client.get("/search", params={"channel": "a" * 100})
                self.assertEqual(accepted.status_code, 200)
                search.assert_called_once()

                search.reset_mock()
                rejected = client.get("/search", params={"channel": "a" * 101})
                self.assertEqual(rejected.status_code, 422)
                self.assertEqual(
                    rejected.json()["detail"][0]["loc"], ["query", "channel"]
                )
                search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
