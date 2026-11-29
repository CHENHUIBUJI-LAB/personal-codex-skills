"""只验证本机接口协议与失败语义；不使用真实账号或访问外部平台。"""

import base64
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SCRIPT = Path(__file__).parent.parent / "scripts" / "cn_search.py"
spec = importlib.util.spec_from_file_location("cn_search", SCRIPT)
cn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cn)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXioAAAAASUVORK5CYII=")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        state = self.server.state
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))) if self.command == "POST" else None
        state["calls"].append((self.command, self.path, body, self.headers.get("Authorization")))
        if state.get("redirect"):
            self.send_response(302)
            self.send_header("Location", "http://example.com/")
            self.end_headers()
            return
        code, payload = state.get("error", (200, None))
        if payload is None:
            data = {
                "/health": {"service": "xiaohongshu-mcp", "version": "fixture"},
                "/api/v1/login/status": {"is_logged_in": state["logged_in"]},
                "/api/v1/login/qrcode": {"is_logged_in": False, "timeout": "4m0s", "img": "data:image/png;base64," + base64.b64encode(PNG).decode()},
                "/api/v1/feeds/search": {"feeds": state["feeds"]},
                "/api/v1/feeds/detail": {"feed_id": "abc123", "data": {"comments": [{"content": "fixture comment"}]}},
            }[self.path]
            payload = {"success": True, "data": data}
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.environment = patch.dict(os.environ, {
            "CN_SEARCH_XHS_URL": "http://127.0.0.1:{}".format(cls.server.server_port),
            "CN_SEARCH_XHS_TOKEN": "fixture-secret",
        })
        cls.environment.start()

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.state = {"calls": [], "logged_in": True, "feeds": [{"id": "abc123", "xsecToken": "tok+en="}]}

    def test_search_unicode_sort_without_redundant_login(self):
        result = cn.main(["xhs", "search", "唯卓仕20 镀膜", "--sort", "最新"])
        self.assertEqual(result["data"]["feeds"][0]["id"], "abc123")
        self.assertEqual(self.server.state["calls"], [("POST", "/api/v1/feeds/search", {
            "keyword": "唯卓仕20 镀膜", "filters": {"sort_by": "最新"}}, "Bearer fixture-secret")])

    def test_empty_results_do_not_hide_login_failure(self):
        self.server.state.update(feeds=[], logged_in=False)
        with self.assertRaises(cn.SearchError) as caught:
            cn.main(["xhs", "search", "fixture"])
        self.assertEqual(caught.exception.code, "LOGIN_REQUIRED")
        self.server.state["logged_in"] = True
        self.assertEqual(cn.main(["xhs", "search", "fixture"])["data"]["feeds"], [])

    def test_original_url_and_reply_controls(self):
        cn.main(["xhs", "detail", "--url", "https://www.xiaohongshu.com/explore/abc123?xsec_token=tok%2Ben%3D",
                 "--comments", "7", "--replies"])
        method, path, body, _ = self.server.state["calls"][0]
        self.assertEqual((method, path), ("POST", "/api/v1/feeds/detail"))
        self.assertEqual((body["feed_id"], body["xsec_token"]), ("abc123", "tok+en="))
        self.assertEqual(body["comment_config"], {"max_comment_items": 7, "click_more_replies": True})
        with self.assertRaises(cn.SearchError) as caught:
            cn.main(["xhs", "detail", "--url", "https://xhslink.com/a/example"])
        self.assertEqual(caught.exception.code, "SHORT_LINK")
        self.assertEqual(len(self.server.state["calls"]), 1)

    def test_qr_is_an_image_not_a_login_success(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "login.png"
            result = cn.main(["xhs", "login", "--output", str(output)])
            self.assertEqual(output.read_bytes(), PNG)
            self.assertFalse(result["is_logged_in"])
            self.assertEqual(result["status"], "awaiting_user_scan")
            self.assertNotIn("base64", json.dumps(result))
            with self.assertRaises(cn.SearchError) as caught:
                cn.main(["xhs", "login", "--output", str(output)])
            self.assertEqual(caught.exception.code, "OUTPUT_EXISTS")
            self.assertEqual(len(self.server.state["calls"]), 1)

    def test_errors_keep_codes_not_private_bodies(self):
        for status, expected in [(401, "SERVICE_AUTH_REQUIRED"), (404, "API_NOT_FOUND"), (429, "RATE_LIMITED"), (500, "UPSTREAM_HTTP_ERROR")]:
            self.server.state["error"] = (status, {"code": "FIXTURE_ERROR", "details": "fixture-secret"})
            with self.assertRaises(cn.SearchError) as caught:
                cn.main(["xhs", "status"])
            result = caught.exception.result()
            self.assertEqual((result["error"], result["http_status"], result["upstream_code"]), (expected, status, "FIXTURE_ERROR"))
            self.assertNotIn("fixture-secret", json.dumps(result))

    def test_endpoint_and_redirect_are_rejected(self):
        for address in ("http://127.0.0.1:bad", "http://127.0.0.1:65536", "http://example.com", "http://127.0.0.1:0"):
            with patch.dict(os.environ, CN_SEARCH_XHS_URL=address):
                with self.assertRaises(cn.SearchError) as caught:
                    cn.main(["xhs", "health"])
                self.assertEqual(caught.exception.code, "INVALID_ENDPOINT")
        self.assertEqual(self.server.state["calls"], [])
        self.server.state["redirect"] = True
        with self.assertRaises(cn.SearchError) as caught:
            cn.main(["xhs", "health"])
        self.assertEqual(caught.exception.code, "SERVICE_REDIRECT")

    def test_health_and_links_do_not_claim_content_access(self):
        result = cn.main(["xhs", "health"])
        self.assertFalse(result["login_checked"])
        result = cn.main(["links", "中文 20/2.8", "--platform", "xhs", "--platform", "xhs"])
        self.assertFalse(result["results_fetched"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["domains"], ["xiaohongshu.com"])


if __name__ == "__main__":
    unittest.main()
