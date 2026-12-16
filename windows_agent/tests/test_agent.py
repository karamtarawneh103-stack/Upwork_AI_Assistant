import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from windows_agent.agent import (AgentError, enrich_search_results_with_details, load_device, read_import_file, resolve_freelancer_account, save_device, validate_job_request)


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
        validate_job_request("find_jobs", {"action": "get", "org_uid": "org-1", "params": {"id": "123"}}, "freelancer")
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "get", "params": {}}, "freelancer")
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "post_job", "params": {}})


    def test_resolves_exactly_one_freelancer_account(self):
        text = json.dumps({"accounts": [
            {"org_uid": "org-1", "role": "freelancer"},
            {"org_uid": "org-2", "role": "client"},
        ]})
        self.assertEqual(resolve_freelancer_account(text), ("org-1", "freelancer"))

    def test_account_resolution_rejects_ambiguous_freelancer_accounts(self):
        text = json.dumps({"accounts": [
            {"org_uid": "org-1", "role": "freelancer"},
            {"org_uid": "org-2", "role": "freelancer"},
        ]})
        with self.assertRaises(AgentError):
            resolve_freelancer_account(text)

    def test_missing_org_uid_or_unverified_role_is_rejected(self):
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "get", "params": {"id": "1"}}, "freelancer")
        with self.assertRaises(AgentError):
            validate_job_request("find_jobs", {"action": "get", "org_uid": "org-1", "params": {"id": "1"}}, "client")

    def test_saved_full_description_skips_find_jobs_get(self):
        class FakeAdapter:
            def __init__(self):
                self.calls = []
            def call(self, tool, arguments, timeout=None):
                self.calls.append((tool, arguments))
                raise AssertionError("get must not be called for a saved full description")
        with patch("windows_agent.agent.api_request", return_value=[{
            "upwork_job_id": "123", "description_clean": "Already saved full text",
            "description_status": "full"
        }]):
            adapter = FakeAdapter()
            result = enrich_search_results_with_details(
                object(), "token", adapter, "org-1", "freelancer",
                {"results": [{"id": "123", "title": "Saved job", "description_snippet": "preview",
                              "description_truncated": True, "is_description_truncated": True,
                              "is_truncated": True, "truncated": True}]},
            )
        self.assertEqual(adapter.calls, [])
        self.assertEqual(result["results"][0]["description"], "Already saved full text")
        self.assertEqual(result["results"][0]["description_clean"], "Already saved full text")
        self.assertEqual(result["results"][0]["full_description"], "Already saved full text")
        self.assertEqual(result["results"][0]["description_status"], "full")
        for flag in ("description_truncated", "is_description_truncated", "is_truncated", "truncated"):
            self.assertNotIn(flag, result["results"][0])
        self.assertNotIn("detail_fetch_errors", result)


    def test_overall_detail_deadline_skips_remaining_jobs_and_reports_each_skip(self):
        class FakeResult:
            def __init__(self, ok, text="", error=""):
                self.ok, self.text, self.error = ok, text, error
        class FakeAdapter:
            timeout = 120
            def __init__(self, clock_state):
                self.calls = []
                self.timeouts = []
                self.clock_state = clock_state
            def call(self, tool, arguments, timeout=None):
                job_id = arguments["params"]["id"]
                self.calls.append(job_id)
                self.timeouts.append(timeout)
                self.clock_state[0] += 86
                return FakeResult(True, text=json.dumps({
                    "id": job_id, "title": "Job " + job_id,
                    "description": "Full original description",
                }))
        clock_state = [100.0]
        clock = lambda: clock_state[0]
        rows = [
            {"id": "first", "title": "First", "description_snippet": "preview"},
            {"id": "second", "title": "Second", "description_snippet": "preview"},
            {"id": "third", "title": "Third", "description_snippet": "preview"},
        ]
        with patch("windows_agent.agent.api_request", return_value=[]):
            adapter = FakeAdapter(clock_state)
            result = enrich_search_results_with_details(
                object(), "token", adapter, "org-1", "freelancer",
                {"results": rows}, time_budget_seconds=85, clock=clock,
            )
        self.assertEqual(adapter.calls, ["first"])
        self.assertEqual(adapter.timeouts, [85.0])
        self.assertEqual(result["results"][0]["description_status"], "full")
        self.assertEqual(len(result["detail_fetch_errors"]), 2)
        self.assertEqual([item["job_id"] for item in result["detail_fetch_errors"]],
                         ["second", "third"])
        self.assertTrue(all("deadline" in item["reason"] for item in result["detail_fetch_errors"]))
        self.assertEqual(adapter.timeout, 120)

    def test_detail_deadline_is_applied_to_each_adapter_call_timeout(self):
        class FakeResult:
            ok = False
            text = ""
            error = "timed out"
        class FakeAdapter:
            timeout = 120
            def __init__(self):
                self.seen_timeout = None
            def call(self, tool, arguments, timeout=None):
                self.seen_timeout = timeout
                return FakeResult()
        adapter = FakeAdapter()
        with patch("windows_agent.agent.api_request", return_value=[]):
            enrich_search_results_with_details(
                object(), "token", adapter, "org-1", "freelancer",
                {"results": [{"id": "one", "description_snippet": "preview"}]},
                time_budget_seconds=12, clock=lambda: 10.0,
            )
        self.assertEqual(adapter.seen_timeout, 12)
        self.assertEqual(adapter.timeout, 120)

    def test_one_detail_failure_does_not_stop_remaining_jobs(self):
        class FakeResult:
            def __init__(self, ok, text="", error=""):
                self.ok, self.text, self.error = ok, text, error
        class FakeAdapter:
            def __init__(self):
                self.calls = []
            def call(self, tool, arguments, timeout=None):
                self.calls.append(arguments["params"]["id"])
                if arguments["params"]["id"] == "bad":
                    return FakeResult(False, error="Upwork returned 403")
                return FakeResult(True, text=json.dumps({
                    "id": "good", "title": "Good job",
                    "description": "Full original description from Upwork",
                }))
        rows = [
            {"id": "bad", "title": "Bad job", "description_snippet": "short preview"},
            {"id": "good", "title": "Good job", "description_snippet": "short preview",
             "description_truncated": True, "is_description_truncated": True,
             "is_truncated": True, "truncated": True},
        ]
        with patch("windows_agent.agent.api_request", return_value=[]):
            adapter = FakeAdapter()
            result = enrich_search_results_with_details(
                object(), "token", adapter, "org-1", "freelancer", {"results": rows}
            )
        self.assertEqual(adapter.calls, ["bad", "good"])
        self.assertEqual(result["results"][1]["description"], "Full original description from Upwork")
        self.assertEqual(result["results"][1]["description_clean"], "Full original description from Upwork")
        self.assertEqual(result["results"][1]["full_description"], "Full original description from Upwork")
        self.assertEqual(result["results"][1]["description_status"], "full")
        for flag in ("description_truncated", "is_description_truncated", "is_truncated", "truncated"):
            self.assertNotIn(flag, result["results"][1])
        self.assertIn("description_fetch_error", result["results"][0])
        self.assertEqual(len(result["detail_fetch_errors"]), 1)
        self.assertEqual(result["detail_fetch_errors"][0]["job_id"], "bad")
        self.assertIn("403", result["detail_fetch_errors"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
