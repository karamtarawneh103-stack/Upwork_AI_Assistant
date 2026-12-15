import tempfile
import unittest
from pathlib import Path

from codex_runtime import resolve_codex_executable


class CodexRuntimeResolutionTests(unittest.TestCase):
    def test_prefers_installed_app_runtime_when_bundle_directory_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            app_dir = root / "app"
            installed = app_dir / "codex-runtime" / "bin" / "codex.exe"
            installed.parent.mkdir(parents=True)
            installed.write_bytes(b"codex-runtime")
            missing_bundle = root / "missing-bundle"

            resolved = resolve_codex_executable(
                app_dir, bundled_dir=missing_bundle,
                path_lookup=lambda _: "global-codex",
                local_app_data=root / "local", home=root / "home",
            )

            self.assertEqual(resolved, str(installed))

    def test_installs_bundled_runtime_when_no_installed_runtime_exists(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            app_dir = root / "app"
            bundled = root / "bundle"
            bundled_exe = bundled / "bin" / "codex.exe"
            bundled_exe.parent.mkdir(parents=True)
            bundled_exe.write_bytes(b"bundled-codex")

            resolved = resolve_codex_executable(
                app_dir, bundled_dir=bundled,
                path_lookup=lambda _: "global-codex",
                local_app_data=root / "local", home=root / "home",
            )

            self.assertEqual(resolved, str(app_dir / "codex-runtime" / "bin" / "codex.exe"))
            self.assertTrue(Path(resolved).is_file())


if __name__ == "__main__":
    unittest.main()
