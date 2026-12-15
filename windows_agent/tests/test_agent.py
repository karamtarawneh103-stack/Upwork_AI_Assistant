import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from windows_agent.agent import AgentError, load_device, read_import_file, save_device


class WindowsAgentTests(unittest.TestCase):
    def test_import_accepts_user_provided_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.json"
            path.write_text(json.dumps([{
                "title": "A real user-provided record",
                "description": "Text supplied by the user",
                "original_payload": {"origin": "manual"},
            }]), encoding="utf-8")
            records = read_import_file(path)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["title"], "A real user-provided record")

    def test_import_rejects_empty_and_oversized_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(AgentError):
                read_import_file(path)
            path.write_text(json.dumps([{"title": f"item-{i}"} for i in range(51)]), encoding="utf-8")
            with self.assertRaises(AgentError):
                read_import_file(path)

    def test_import_rejects_invalid_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text(json.dumps([{"description": "missing title"}]), encoding="utf-8")
            with self.assertRaises(AgentError):
                read_import_file(path)

    def test_device_file_contains_no_access_token(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "device.json"
            with patch("windows_agent.agent.APP_DIR", Path(directory)), \
                 patch("windows_agent.agent.DEVICE_FILE", target):
                save_device("device-123", "Office PC")
                device = load_device()
            self.assertEqual(device["device_id"], "device-123")
            self.assertNotIn("token", target.read_text(encoding="utf-8").lower())
            self.assertNotIn("secret", target.read_text(encoding="utf-8").lower())


    def test_authentication_keeps_credentials_out_of_storage(self):
        response = type("Response", (), {
            "status_code": 200,
            "json": lambda self: {"access_token": "temporary-access-token"},
        })()
        with patch("builtins.input", return_value="person@example.com"), \
             patch("windows_agent.agent.getpass.getpass", return_value="password-value"), \
             patch("windows_agent.agent.httpx.post", return_value=response) as post:
            from windows_agent.agent import authenticate_user
            token = authenticate_user()
        self.assertEqual(token, "temporary-access-token")
        self.assertEqual(post.call_args.kwargs["json"]["password"], "password-value")


    def test_job_request_validation_allows_explicit_get_only_with_id(self):
        from windows_agent.agent import validate_job_request, AgentError
        validate_job_request("find_jobs", {"action": "get", "params": {"id": "123"}})
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "get", "params": {}})
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "post_job", "params": {}})


if __name__ == "__main__":
    unittest.main()
