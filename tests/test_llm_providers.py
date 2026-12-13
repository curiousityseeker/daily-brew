"""Checks llm.py request building and response parsing against a LOCAL fake server.

This proves our code handles Gemini-shaped and OpenAI-shaped JSON, sends the right headers, counts thinking
tokens as output, and retries on 429. It does NOT prove the live APIs still behave this way: run
`python llm.py` with a real key for that.
"""
import io
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import llm


class FakeAPI(BaseHTTPRequestHandler):
    seen = []          # (path, headers, json body)
    fail_first = 0     # number of 429s to return before succeeding

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeAPI.seen.append((self.path, dict(self.headers), body))
        if FakeAPI.fail_first > 0:
            FakeAPI.fail_first -= 1
            self.send_response(429); self.end_headers(); self.wfile.write(b'{"error":"slow down"}'); return
        if "generateContent" in self.path:
            out = {"candidates": [{"content": {"parts": [{"text": "gemini says hi", "thought": False}]}}],
                   "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 10, "thoughtsTokenCount": 7}}
        else:
            out = {"choices": [{"message": {"content": "openai-style hi"}}],
                   "usage": {"prompt_tokens": 55, "completion_tokens": 6}}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class TestProviders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeAPI)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeAPI.seen.clear(); FakeAPI.fail_first = 0

    def test_gemini_request_and_usage(self):
        env = {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k123", "GEMINI_BASE_URL": self.base + "/v1beta",
               "GEMINI_THINKING": "minimal", "LLM_RETRY_DELAY_S": "0.01"}
        with mock.patch.dict(os.environ, env):
            text, tin, tout = llm.call_llm("SYS", "USER")
        self.assertEqual((text, tin), ("gemini says hi", 120))
        self.assertEqual(tout, 17)  # 10 answer + 7 thinking: thinking tokens are billed as output
        path, headers, body = FakeAPI.seen[0]
        headers = {k.lower(): v for k, v in headers.items()}  # header names are case-insensitive (urllib capitalises them)
        self.assertTrue(path.endswith("/models/gemini-3.1-flash-lite:generateContent"))
        self.assertEqual(headers["x-goog-api-key"], "k123")
        self.assertIn("brew-buddy", headers["user-agent"])
        self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "SYS")
        self.assertEqual(body["contents"][0]["parts"][0]["text"], "USER")
        self.assertEqual(body["generationConfig"]["thinkingConfig"], {"thinkingLevel": "minimal"})
        self.assertEqual(body["generationConfig"]["temperature"], 0.0)

    def test_gemini_numeric_thinking_means_budget(self):
        env = {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k", "GEMINI_BASE_URL": self.base, "GEMINI_THINKING": "0"}
        with mock.patch.dict(os.environ, env):
            llm.call_llm("s", "u")
        self.assertEqual(FakeAPI.seen[0][2]["generationConfig"]["thinkingConfig"], {"thinkingBudget": 0})

    def test_openai_compatible(self):
        env = {"LLM_PROVIDER": "openai", "LLM_API_KEY": "gk", "LLM_MODEL": "llama-x", "LLM_BASE_URL": self.base}
        with mock.patch.dict(os.environ, env):
            text, tin, tout = llm.call_llm("SYS", "USER")
        self.assertEqual((text, tin, tout), ("openai-style hi", 55, 6))
        path, headers, body = FakeAPI.seen[0]
        headers = {k.lower(): v for k, v in headers.items()}
        self.assertEqual(path, "/chat/completions")
        self.assertEqual(headers["authorization"], "Bearer gk")
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual(body["max_tokens"], 400)

    def test_retries_on_429_then_succeeds(self):
        FakeAPI.fail_first = 2
        env = {"LLM_PROVIDER": "openai", "LLM_API_KEY": "k", "LLM_MODEL": "m", "LLM_BASE_URL": self.base,
               "LLM_RETRY_DELAY_S": "0.01"}
        with mock.patch.dict(os.environ, env), mock.patch("sys.stderr", new_callable=io.StringIO) as stderr:
            text, _, _ = llm.call_llm("s", "u")
        self.assertEqual(text, "openai-style hi")
        self.assertEqual(len(FakeAPI.seen), 3)
        self.assertEqual(
            stderr.getvalue().splitlines(),
            [
                "  [llm] HTTP 429, retrying in 0.01s ...",
                "  [llm] HTTP 429, retrying in 0.02s ...",
            ],
        )

    def test_missing_key_gives_a_clear_error(self):
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "gemini"}, clear=False):
            os.environ.pop("GEMINI_API_KEY", None)
            with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY"):
                llm.call_llm("s", "u")

    def test_mock_provider_lists_kb_ids_and_never_hits_network(self):
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "mock"}):
            text, tin, tout = llm.call_llm("id: kb-001\nid: kb-009\n", "q")
        self.assertIn("kb-001, kb-009", text)
        self.assertGreater(tin, 0)


if __name__ == "__main__":
    unittest.main()
