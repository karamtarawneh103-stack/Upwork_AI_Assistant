import os
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from backend.ai_service import generate_text


class GeminiAdapterTests(unittest.TestCase):
    def test_missing_key_returns_explicit_unavailable(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                generate_text(system_instruction="system", user_input="input")
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.detail["code"], "ai_provider_not_configured")

    def test_extracts_interactions_output_text(self):
        response = Mock(status_code=200)
        response.json.return_value = {"output_text": "Generated response"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "approved-model"}):
            with patch("backend.ai_service.httpx.post", return_value=response) as post:
                result = generate_text(system_instruction="system", user_input="input")
        self.assertEqual(result, "Generated response")
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "test-key")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "approved-model")

    def test_extracts_interactions_model_output_step(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "status": "completed",
            "steps": [
                {"type": "thought", "content": []},
                {"type": "model_output", "content": [
                    {"type": "text", "text": "Actual Interactions API response"}
                ]},
            ],
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "approved-model"}):
            with patch("backend.ai_service.httpx.post", return_value=response):
                result = generate_text(system_instruction="system", user_input="input")
        self.assertEqual(result, "Actual Interactions API response")

    def test_quota_error_does_not_fallback(self):
        response = Mock(status_code=429)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "approved-model"}):
            with patch("backend.ai_service.httpx.post", return_value=response) as post:
                with self.assertRaises(HTTPException) as raised:
                    generate_text(system_instruction="system", user_input="input")
        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(raised.exception.detail["code"], "ai_quota_exhausted_or_limited")
        self.assertEqual(post.call_count, 1)

    def test_extracts_text_content_blocks(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "output": [{"type": "message", "content": [
                {"type": "text", "text": "First"},
                {"type": "text", "text": "Second"},
            ]}]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "approved-model"}):
            with patch("backend.ai_service.httpx.post", return_value=response):
                result = generate_text(system_instruction="system", user_input="input")
        self.assertEqual(result, "First\nSecond")


if __name__ == "__main__":
    unittest.main()
