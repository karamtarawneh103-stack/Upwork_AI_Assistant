import subprocess
import sys
import threading
import time
import unittest

from mcp_adapter import CodexMCPAdapter, _communicate_cancellable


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

    def test_missing_codex_is_reported(self):
        adapter = CodexMCPAdapter(executable=None)
        adapter.executable = None
        result = adapter.call("find_jobs", {"action": "search", "params": {}})
        self.assertFalse(result.ok)
        self.assertIn("not found", result.error)


if __name__ == "__main__":
    unittest.main()
