import sys
import unittest
from unittest.mock import patch

from windows_agent import exe_entry


class ExecutableEntryTests(unittest.TestCase):
    def test_double_click_defaults_to_poll_mode(self):
        with patch.object(sys, "argv", ["UpworkAgent.exe"]):
            with patch.object(exe_entry, "configure_codex_path"):
                with patch.object(exe_entry, "agent_main", return_value=0):
                    self.assertEqual(exe_entry.run(), 0)
            self.assertEqual(sys.argv, ["UpworkAgent.exe", "--poll"])

    def test_explicit_arguments_are_preserved(self):
        with patch.object(sys, "argv", ["UpworkAgent.exe", "--register"]):
            with patch.object(exe_entry, "configure_codex_path"):
                with patch.object(exe_entry, "agent_main", return_value=0) as agent_main:
                    self.assertEqual(exe_entry.run(), 0)
            agent_main.assert_called_once_with()
            self.assertEqual(sys.argv, ["UpworkAgent.exe", "--register"])

    def test_error_waits_for_user_before_exit(self):
        with patch.object(sys, "argv", ["UpworkAgent.exe"]):
            with patch.object(exe_entry, "configure_codex_path"):
                with patch.object(exe_entry, "agent_main", return_value=1):
                    with patch("builtins.input") as pause:
                        self.assertEqual(exe_entry.run(), 1)
            pause.assert_called_once()


if __name__ == "__main__":
    unittest.main()
