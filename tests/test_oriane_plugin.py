import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" if (ROOT / "src").is_dir() else ROOT
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import oriane_client  # noqa: E402


def _mock_response(payload: dict, status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = None
    return resp


class OrianeClientTests(unittest.TestCase):
    @patch("oriane_client.urllib.request.urlopen")
    def test_validate_api_key_calls_workspace(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"data": {"id": "ws_1", "name": "Demo"}})

        result = oriane_client.validate_api_key("orn_secret_123")

        self.assertEqual(result["data"]["id"], "ws_1")
        req = mock_urlopen.call_args.args[0]
        self.assertEqual(req.full_url, "https://connect.oriane.xyz/rest/workspace")
        self.assertEqual(req.get_method(), "GET")
        self.assertEqual(req.headers["Authorization"], "Bearer orn_secret_123")
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 30.0)

    @patch("oriane_client.urllib.request.urlopen")
    def test_search_contents_builds_or_query_across_three_angles(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"data": {"results": []}}, status=206)

        result = oriane_client.search_contents(
            "orn_key",
            {
                "query": "skincare routine",
                "platform": "tiktok",
                "author_handles": "@nike, adidas",
                "hashtags": "#beauty, glow",
                "min_views": 50000,
                "published_after": "2026-12-01",
                "limit": 5,
            },
        )

        self.assertEqual(result, {"data": {"results": []}})
        req = mock_urlopen.call_args.args[0]
        self.assertIn("/contents/search?", req.full_url)
        self.assertIn("projection=basic", req.full_url)
        self.assertIn("limit=5", req.full_url)
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["operator"], "or")
        self.assertEqual([q["name"] for q in body["queries"]], ["spoken", "on_screen", "caption"])
        for branch in body["queries"]:
            self.assertEqual(branch["filters"]["platform"], {"includes": ["tiktok"]})
            self.assertEqual(branch["filters"]["profileHandle"], {"exactMatch": {"values": ["nike", "adidas"]}})
            self.assertEqual(branch["filters"]["hashtags"], {"exactMatch": {"values": ["beauty", "glow"]}})
            self.assertEqual(branch["filters"]["viewsCount"], {"min": 50000})
            self.assertEqual(branch["filters"]["publishedAt"], {"after": "2026-12-01"})

    @patch("oriane_client.urllib.request.urlopen")
    def test_search_profiles_builds_filters(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"data": {"results": [{"handle": "nike"}]}})

        oriane_client.search_profiles(
            "orn_key",
            {"bio_query": "running", "min_followers": 10000, "verified": "true", "platform": "instagram"},
        )

        req = mock_urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["operator"], "and")
        self.assertEqual(body["filters"]["bio"], {"includesFuzzy": {"values": ["running"]}})
        self.assertEqual(body["filters"]["followersCount"], {"min": 10000})
        self.assertTrue(body["filters"]["isVerified"])

    @patch("oriane_client.urllib.request.urlopen")
    def test_create_asset_text_and_image(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"data": {"id": "ast_123"}})

        oriane_client.create_asset("orn_key", {"asset_type": "text", "text": "red sports car"})
        body_text = json.loads(mock_urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(body_text, {"type": "text", "text": "red sports car"})

        oriane_client.create_asset(
            "orn_key", {"asset_type": "image", "image_url": "https://example.com/product.jpg"}
        )
        body_img = json.loads(mock_urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(
            body_img, {"type": "image", "image": {"type": "url", "url": "https://example.com/product.jpg"}}
        )

    def test_create_asset_rejects_non_https_image(self) -> None:
        with self.assertRaises(oriane_client.OrianeError):
            oriane_client.create_asset("orn_key", {"asset_type": "image", "image_url": "http://example.com/a.jpg"})

    @patch("oriane_client.urllib.request.urlopen")
    def test_acquire_contents_and_profiles(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"data": {"results": []}})

        oriane_client.acquire_contents("orn_key", {"platform": "youtube", "author_handles": "@mkbhd", "limit": 3})
        req = mock_urlopen.call_args.args[0]
        self.assertIn("/contents/acquire?", req.full_url)
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(
            body,
            {
                "operator": "and",
                "filters": {
                    "platform": {"includes": ["youtube"]},
                    "profileHandle": {"exactMatch": {"values": ["mkbhd"]}},
                },
            },
        )

        oriane_client.acquire_profiles("orn_key", {"platform": "instagram", "handles": "@nike"})
        req2 = mock_urlopen.call_args.args[0]
        self.assertIn("/profiles/acquire?", req2.full_url)
        body2 = json.loads(req2.data.decode("utf-8"))
        self.assertEqual(body2["filters"]["handle"], {"exactMatch": {"values": ["nike"]}})

    @patch("oriane_client.urllib.request.urlopen")
    def test_http_errors_never_leak_api_key(self, mock_urlopen: MagicMock) -> None:
        secret = "orn_super_secret_token_999"
        for code, expected in [(401, "Authentication failed"), (402, "Insufficient Oriane credits"), (429, "rate limit")]:
            err = urllib.error.HTTPError(
                "https://connect.oriane.xyz/rest/workspace",
                code,
                "error",
                {},
                io.BytesIO(b'{"message":"bad request"}'),
            )
            mock_urlopen.side_effect = err
            with self.assertRaises(oriane_client.OrianeError) as ctx:
                oriane_client.validate_api_key(secret)
            self.assertIn(expected, str(ctx.exception))
            self.assertNotIn(secret, str(ctx.exception))

    def test_validation_rejects_empty_search_and_bad_dates(self) -> None:
        with self.assertRaises(oriane_client.OrianeError):
            oriane_client.search_contents("orn_key", {})
        with self.assertRaises(oriane_client.OrianeError):
            oriane_client.search_contents("orn_key", {"query": "test", "published_after": "12/01/2026"})
        with self.assertRaises(oriane_client.OrianeError):
            oriane_client.acquire_contents(
                "orn_key", {"platform": "tiktok", "author_handles": "a", "platform_ids": "123"}
            )


if __name__ == "__main__":
    unittest.main()
