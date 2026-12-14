import subprocess
import sys
import threading
import time
import unittest

from mcp_adapter import CodexMCPAdapter, _communicate_cancellable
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
        payload = "\\n".join([
            json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "account list result"}}),
            json.dumps({"type": "turn.completed", "output_text": "completed"}),
        ])
        self.assertEqual(CodexMCPAdapter._last_assistant_text(payload),
                         "account list result\\ncompleted")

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

    def test_missing_codex_is_reported(self):
        adapter = CodexMCPAdapter(executable=None)
        adapter.executable = None
        result = adapter.call("find_jobs", {"action": "search", "params": {}})
        self.assertFalse(result.ok)
        self.assertIn("not found", result.error)


if __name__ == "__main__":
    unittest.main()
