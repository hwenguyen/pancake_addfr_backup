import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import bot


def _mock_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text or (json.dumps(json_data) if json_data is not None else "")
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    resp.raise_for_status.return_value = None
    return resp


class BotUnitTests(unittest.TestCase):
    def test_normalize_phone(self):
        self.assertEqual(bot.normalize_phone("364235144"), ("0364235144", "+84364235144"))
        self.assertEqual(bot.normalize_phone("0937967193"), ("0937967193", "+84937967193"))
        self.assertEqual(bot.normalize_phone("+84 978-836-385"), ("0978836385", "+84978836385"))
        self.assertEqual(bot.normalize_phone("84912345678"), ("0912345678", "+84912345678"))
        self.assertEqual(bot.normalize_phone(""), ("", ""))

    def test_should_skip_source(self):
        self.assertTrue(bot.should_skip_source("ezexcel-dung-thu | zalo/zalo/zalo"))
        self.assertTrue(bot.should_skip_source("Học Excel - tải file miễn phí"))
        self.assertTrue(bot.should_skip_source("hoi-vien"))
        self.assertFalse(bot.should_skip_source("qua-tang-prompt-ai"))
        self.assertFalse(bot.should_skip_source("Landing khóa AI nâng cao cho Kế toán"))

    def test_load_jwt_from_state(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(
                {
                    "cookies": [
                        {"name": "jwt", "value": "other_jwt", "domain": "other.com"},
                        {"name": "jwt", "value": "vn_jwt", "domain": "pancake.vn"},
                    ]
                },
                tmp,
            )
            tmp_path = tmp.name
        try:
            self.assertEqual(bot.load_jwt_from_state(tmp_path), "vn_jwt")
        finally:
            os.remove(tmp_path)

    def test_process_via_pancake_full_flow(self):
        client = bot.PancakeClient("fake_jwt")
        client.session = MagicMock()
        client.session.request.side_effect = [
            _mock_response(200, {"success": True, "categorized": {"activated": [{"id": "pzl_123", "name": "Eztech Consultant"}]}}),
            _mock_response(200, {"success": True, "settings": {"tags": [{"id": 43, "text": "Web", "color": "#1cae67"}]}}),
            _mock_response(200, {"success": True, "users": [{"uid": "999", "display_name": "Khách A"}]}),
            _mock_response(200, {"success": True, "data": {"success": True}}),
            _mock_response(200, {"success": True, "id": "pzl_u_123_999", "customers": [{"id": "cust_1"}], "tags": []}),
            _mock_response(200, {"success": True}),
            _mock_response(200, {"success": True}),
            _mock_response(200, {"success": True, "data": [43]}),
        ]

        client.init()
        res = bot.process_via_pancake(client, "0364235144", "+84364235144", "qua-tang-prompt-ai", "Tư vấn AI")
        self.assertTrue(res)
        self.assertEqual(client.session.request.call_count, 8)

    def test_process_not_found_and_search_error(self):
        client = bot.PancakeClient("fake_jwt")
        client.page_id = "pzl_123"
        client.session = MagicMock()

        client.session.request.return_value = _mock_response(200, {"success": True, "users": []})
        self.assertEqual(bot.process_via_pancake(client, "0900000000", "+84900000000", "contact-page", ""), "NOT_FOUND")

        client.session.request.return_value = _mock_response(200, {"success": False, "message": "Zalo disconnected"})
        self.assertFalse(bot.process_via_pancake(client, "0900000000", "+84900000000", "contact-page", ""))

    def test_auth_expired_and_429_retry(self):
        client = bot.PancakeClient("expired_jwt")
        client.session = MagicMock()
        client.session.request.return_value = _mock_response(200, {"success": False, "error_code": 102, "message": "Invalid access_token"})
        with self.assertRaises(bot.PancakeAuthError):
            client.init()

        client2 = bot.PancakeClient("ok_jwt")
        client2.session = MagicMock()
        client2.session.request.side_effect = [
            _mock_response(429, {"success": False, "error_code": 429}),
            _mock_response(200, {"success": True, "categorized": {"activated": [{"id": "pzl_123", "name": "Eztech Consultant"}]}}),
            _mock_response(200, {"success": True, "settings": {"tags": []}}),
        ]
        with patch("bot.time.sleep"):
            client2.init()
        self.assertEqual(client2.page_id, "pzl_123")


if __name__ == "__main__":
    unittest.main()
