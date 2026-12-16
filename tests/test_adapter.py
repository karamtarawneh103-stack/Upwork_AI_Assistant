import json
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from mcp_adapter import CodexMCPAdapter, READ_ONLY_TOOLS, _communicate_cancellable, _matches_upwork_tool
from codex_runtime import resolve_codex_executable


class AdapterSafetyTests(unittest.TestCase):
    def test_non_allowlisted_tool_is_rejected(self):
        adapter = CodexMCPAdapter(executable="codex")
        result = adapter.call("send_message", {"text": "not allowed"})
        self.assertFalse(result.ok)
        self.assertIn("read-only", result.error)

    def test_text_task_honors_pre_cancelled_event(self):
        adapter = CodexMCPAdapter(executable="codex")
        cancel = threading.Event()
        cancel.set()
        result = adapter.text_task("Translate", "actual source", cancel_event=cancel)
        self.assertFalse(result.ok)
        self.assertTrue(result.cancelled)

    def test_process_output_is_drained_without_pipe_deadlock(self):
        proc = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdout.write('x' * 1000000)"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stdout, stderr, cancelled, timed_out = _communicate_cancellable(
            proc, time.monotonic() + 10, None)
        self.assertEqual(len(stdout), 1000000)
        self.assertEqual(stderr, "")
        self.assertFalse(cancelled)
        self.assertFalse(timed_out)

    def test_mcp_status_requires_explicit_oauth_authentication(self):
        from mcp_adapter import _classify_mcp_status
        self.assertEqual(
            _classify_mcp_status("upwork https://mcp.upwork.com/mcp (needs login)", 0),
            ("configured", "unauthenticated"),
        )
        self.assertEqual(
            _classify_mcp_status("upwork https://mcp.upwork.com/mcp connected", 0),
            ("configured", "authenticated"),
        )
        self.assertEqual(_classify_mcp_status("No MCP servers configured", 0), ("not_configured", "unknown"))
        self.assertEqual(_classify_mcp_status("upwork", 1), ("error", "unknown"))

    def test_bundled_codex_runtime_is_extracted_and_preferred(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root / "bundle"
            exe = bundle / "bin" / "codex.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"test executable")
            result = resolve_codex_executable(root / "app", bundled_dir=bundle,
                path_lookup=lambda _: None, local_app_data=root / "local", home=root / "home")
            expected = root / "app" / "codex-runtime" / "bin" / "codex.exe"
            self.assertEqual(result, str(expected))
            self.assertTrue(expected.is_file())

    def test_official_codex_install_location_is_checked(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root / "home" / ".codex" / "packages" / "standalone" / "current" / "bin" / "codex.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"test executable")
            result = resolve_codex_executable(root / "app", bundled_dir=root / "missing",
                path_lookup=lambda _: None, local_app_data=root / "local", home=root / "home")
            self.assertEqual(result, str(exe))
    def test_codex_jsonl_parser_supports_direct_item_text_and_response_output(self):
        import json
        payload = "\n".join([
            json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "account list result"}}),
            json.dumps({"type": "turn.completed", "output_text": "completed"}),
        ])
        self.assertEqual(CodexMCPAdapter._last_assistant_text(payload),
                         "account list result\ncompleted")

    def test_jsonl_diagnostics_report_structure_without_payload(self):
        import json
        payload = json.dumps({"type": "item.completed",
                              "item": {"type": "mcp_tool_call", "arguments": {"secret": "private"}}})
        summary = CodexMCPAdapter._jsonl_diagnostics(payload)
        self.assertIn("item.completed", summary)
        self.assertIn("mcp_tool_call", summary)
        self.assertNotIn("private", summary)

    def test_safe_diagnostic_redacts_urls_and_credential_values(self):
        value = CodexMCPAdapter._safe_diagnostic(
            "failed https://example.com/callback?code=secret access_token=abc123")
        self.assertNotIn("example.com", value)
        self.assertNotIn("secret", value)
        self.assertNotIn("abc123", value)


    def _run_adapter_with_jsonl(self, events, stderr_text="", sleep_after=20, requested_tool="find_jobs"):
        lines = "\n".join(json.dumps(event) for event in events)
        if len(stderr_text) > 100_000 and stderr_text and len(set(stderr_text)) == 1:
            stderr_write = f"sys.stderr.write({stderr_text[0]!r} * {len(stderr_text)}); sys.stderr.flush()"
        else:
            stderr_write = f"sys.stderr.write({stderr_text!r}); sys.stderr.flush()"
        script = (
            "import sys,time\n"
            f"{stderr_write}\n"
            f"sys.stdout.write({lines!r} + '\\n'); sys.stdout.flush()\n"
            f"time.sleep({sleep_after})\n"
        )
        real_popen = subprocess.Popen
        def popen(*args, **kwargs):
            return real_popen(
                [sys.executable, "-u", "-c", script],
                stdin=kwargs.get("stdin"), stdout=kwargs.get("stdout"),
                stderr=kwargs.get("stderr"), text=True,
                encoding=kwargs.get("encoding"), errors=kwargs.get("errors"),
                cwd=kwargs.get("cwd"), bufsize=kwargs.get("bufsize", -1),
            )
        with patch("mcp_adapter.subprocess.Popen", side_effect=popen):
            adapter = CodexMCPAdapter(executable="codex", timeout=4, min_interval=0)
            return adapter.call(requested_tool, {"action": "search", "org_uid": "verified-org", "params": {}})

    def test_completed_codex_apps_upwork_call_returns_structured_content_without_turn_completed(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {
                "id": "call-1", "type": "mcp_tool_call",
                "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                "result": {"structured_content": {"jobs": [{"id": "real-123"}]}},
            },
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(json.loads(result.text), {"jobs": [{"id": "real-123"}]})
        self.assertLess(result.elapsed_seconds, 4)

    def test_completed_codex_apps_upwork_call_accepts_camel_case_structured_content(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {
                "id": "call-camel", "type": "mcp_tool_call",
                "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                "result": {"structuredContent": {"jobs": [{"id": "camel-123"}]}},
            },
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(json.loads(result.text), {"jobs": [{"id": "camel-123"}]})

    def test_null_structured_content_falls_back_to_content(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {
                "id": "call-fallback-null", "type": "mcp_tool_call",
                "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                "result": {"structured_content": None, "content": [{"type": "text", "text": "{\"fallback\":true}"}]},
            },
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.text, '{"fallback":true}')

    def test_empty_structured_content_falls_back_to_content(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {
                "id": "call-fallback-empty", "type": "mcp_tool_call",
                "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                "result": {"structuredContent": {}, "content": "usable content"},
            },
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.text, "usable content")

    def test_per_call_timeout_includes_minimum_interval_wait(self):
        adapter = CodexMCPAdapter(executable="codex", timeout=10, min_interval=1)
        adapter._last_call = time.monotonic()
        with patch("mcp_adapter.subprocess.Popen") as popen:
            result = adapter.call("find_jobs", {"action": "search", "params": {}}, timeout=0.04)
        self.assertFalse(result.ok)
        self.assertIn("timed out", result.error)
        self.assertGreaterEqual(result.elapsed_seconds, 0.03)
        popen.assert_not_called()

    def test_completed_codex_apps_upwork_call_accepts_content_blocks(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {
                "id": "call-2", "type": "mcp_tool_call",
                "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                "result": {"content": [{"type": "text", "text": "{\"ok\":true}"}]},
            },
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.text, '{"ok":true}')

    def test_mcp_server_mismatch_is_rejected(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "call-3", "type": "mcp_tool_call",
                     "server": "other_server", "tool": "upwork",
                     "result": {"content": "not accepted"}},
        }])
        self.assertFalse(result.ok)
        self.assertIn("requested read-only Upwork tool", result.error)

    def test_mcp_tool_mismatch_is_rejected(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "call-4", "type": "mcp_tool_call",
                     "server": "codex_apps", "tool": "other_tool",
                     "result": {"content": "not accepted"}},
        }])
        self.assertFalse(result.ok)
        self.assertIn("requested read-only Upwork tool", result.error)

    def test_multiple_mcp_invocations_are_rejected_before_result(self):
        result = self._run_adapter_with_jsonl([
            {"type": "item.started", "item": {"id": "call-a", "type": "mcp_tool_call",
             "server": "codex_apps", "tool": "upwork.upwork__find_jobs"}},
            {"type": "item.started", "item": {"id": "call-b", "type": "mcp_tool_call",
             "server": "codex_apps", "tool": "upwork.upwork__find_jobs"}},
            {"type": "item.completed", "item": {"id": "call-a", "type": "mcp_tool_call",
             "server": "codex_apps", "tool": "upwork.upwork__find_jobs", "result": {"content": "duplicate"}}},
        ])
        self.assertFalse(result.ok)
        self.assertIn("more than one MCP tool call", result.error)

    def test_stderr_is_drained_while_mcp_result_arrives(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "call-5", "type": "mcp_tool_call",
                     "server": "codex_apps", "tool": "upwork.upwork__find_jobs",
                     "result": {"content": "ok"}},
        }], stderr_text="x" * 1_000_000)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.text, "ok")


    def test_direct_upwork_server_accepts_real_list_accounts_event_and_null_structured_content(self):
        payload = json.dumps({"accounts": [{"role": "TALENT"}]})
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "direct-list", "type": "mcp_tool_call",
                     "server": "upwork", "tool": "upwork__list_accounts",
                     "result": {"content": [{"type": "text", "text": payload}],
                                "structured_content": None},
                     "status": "completed"},
        }], requested_tool="list_accounts")
        self.assertTrue(result.ok, result.error)
        self.assertEqual(json.loads(result.text), {"accounts": [{"role": "TALENT"}]})

    def test_direct_upwork_server_accepts_find_jobs_tool(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "direct-search", "type": "mcp_tool_call",
                     "server": "upwork", "tool": "upwork__find_jobs",
                     "result": {"content": [{"type": "text", "text": "{\"jobs\":[]}"}],
                                "structured_content": None},
                     "status": "completed"},
        }])
        self.assertTrue(result.ok, result.error)
        self.assertEqual(json.loads(result.text), {"jobs": []})

    def test_direct_upwork_server_accepts_get_job_details_tool(self):
        result = self._run_adapter_with_jsonl([{
            "type": "item.completed",
            "item": {"id": "direct-details", "type": "mcp_tool_call",
                     "server": "upwork", "tool": "upwork__get_job_details",
                     "result": {"content": [{"type": "text", "text": "{\"description\":\"full\"}"}],
                                "structured_content": None},
                     "status": "completed"},
        }], requested_tool="get_job_details")
        self.assertTrue(result.ok, result.error)
        self.assertEqual(json.loads(result.text), {"description": "full"})

    def test_upwork_server_accepts_bare_requested_tool_name(self):
        self.assertTrue(_matches_upwork_tool("upwork", "find_jobs", "find_jobs"))

    def test_upwork_server_accepts_namespaced_tool_name(self):
        self.assertTrue(_matches_upwork_tool("upwork", "upwork.upwork__find_jobs", "find_jobs"))

    def test_codex_apps_server_accepts_both_documented_tool_name_shapes(self):
        self.assertTrue(_matches_upwork_tool("codex_apps", "upwork__find_jobs", "find_jobs"))
        self.assertTrue(_matches_upwork_tool("codex_apps", "upwork.upwork__find_jobs", "find_jobs"))

    def test_get_job_details_is_allowlisted_but_write_tools_are_not(self):
        self.assertIn("get_job_details", READ_ONLY_TOOLS)
        self.assertNotIn("send_message", READ_ONLY_TOOLS)

    def test_missing_codex_is_reported(self):
        adapter = CodexMCPAdapter(executable=None)
        adapter.executable = None
        result = adapter.call("find_jobs", {"action": "search", "params": {}})
        self.assertFalse(result.ok)
        self.assertIn("not found", result.error)


if __name__ == "__main__":
    unittest.main()
