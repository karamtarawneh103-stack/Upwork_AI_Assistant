"""Console entry point used only by the standalone UpworkAgent executable."""
from __future__ import annotations

import os
from pathlib import Path
import sys

from codex_runtime import resolve_codex_executable
from windows_agent.agent import main as agent_main


def configure_codex_path() -> None:
    """Expose the user's existing official Codex CLI to the bundled agent."""
    app_dir = Path(os.getenv("LOCALAPPDATA", Path.home())) / "UpworkAIAssistant"
    executable = resolve_codex_executable(app_dir)
    if executable:
        codex_directory = str(Path(executable).resolve().parent)
        current_path = os.environ.get("PATH", "")
        os.environ["PATH"] = codex_directory + os.pathsep + current_path


def run() -> int:
    # A double-click supplies no arguments; start the persistent polling mode.
    if len(sys.argv) == 1:
        sys.argv.append("--poll")

    try:
        configure_codex_path()
        exit_code = agent_main()
    except Exception as exc:
        print(f"Agent error: {exc}", file=sys.stderr)
        exit_code = 1

    if exit_code not in (0, 130):
        print(f"\nUpworkAgent stopped with an error (exit code {exit_code}).")
        try:
            input("Press Enter to close this window...")
        except EOFError:
            pass
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run())
