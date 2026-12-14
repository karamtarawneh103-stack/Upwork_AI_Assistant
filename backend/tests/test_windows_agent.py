import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from windows_agent.agent import AgentError, authenticate_user, load_device, read_import_file, save_device


class WindowsAgentIntegrationTests(unittest.TestCase):
    def test_import_validates_user_provided_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            path.write_text(json.dumps([{"title": "User supplied", "description": "Details"}]), encoding="utf-8")
            self.assertEqual(read_import_file(path)[0]["title"], "User supplied")

    def test_import_rejects_empty_or_oversized_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(AgentError):
                read_import_file(path)
            path.write_text(json.dumps([{"title": str(i)} for i in range(51)]), encoding="utf-8")
            with self.assertRaises(AgentError):
                read_import_file(path)

    def test_device_persistence_does_not_include_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "device.json"
            with patch("windows_agent.agent.APP_DIR", Path(directory)):
                with patch("windows_agent.agent.DEVICE_FILE", target):
                    save_device("device-id", "Workstation")
                    self.assertEqual(load_device()["device_id"], "device-id")
            raw = target.read_text(encoding="utf-8").lower()
            self.assertNotIn("password", raw)
            self.assertNotIn("token", raw)

    def test_supabase_login_keeps_password_memory_only(self):
        response = type("Response", (), {
            "status_code": 200,
            "json": lambda self: {"access_token": "temporary-token"},
        })()
        with patch("builtins.input", return_value="user@example.com"):
            with patch("windows_agent.agent.getpass.getpass", return_value="temporary-password"):
                with patch("windows_agent.agent.httpx.post", return_value=response) as post:
                    token = authenticate_user()
        self.assertEqual(token, "temporary-token")
        self.assertEqual(post.call_args.kwargs["json"]["password"], "temporary-password")


if __name__ == "__main__":
    unittest.main()
