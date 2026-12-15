from __future__ import annotations
import os, shutil, sys
from pathlib import Path

def resolve_codex_executable(app_dir: Path, bundled_dir: Path | None = None, path_lookup=None, local_app_data: Path | None = None, home: Path | None = None) -> str | None:
    app_dir = Path(app_dir)
    if bundled_dir is None:
        bundled_dir = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'codex_runtime'
    bundled_dir = Path(bundled_dir)
    bundled_exe = bundled_dir / 'bin' / 'codex.exe'
    installed_dir = app_dir / 'codex-runtime'
    installed_exe = installed_dir / 'bin' / 'codex.exe'
    # Prefer the runtime already installed beside this application. Packaged
    # builds may not expose a _MEIPASS/codex_runtime directory, so checking only
    # bundled_exe first can silently fall through to an unrelated global Codex.
    if installed_exe.is_file():
        return str(installed_exe)
    if bundled_exe.is_file():
        app_dir.mkdir(parents=True, exist_ok=True)
        staging = app_dir / 'codex-runtime.installing'
        if staging.exists(): shutil.rmtree(staging)
        shutil.copytree(bundled_dir, staging)
        if not (staging / 'bin' / 'codex.exe').is_file():
            shutil.rmtree(staging, ignore_errors=True)
            return None
        if installed_dir.exists(): shutil.rmtree(installed_dir)
        staging.replace(installed_dir)
        if installed_exe.is_file():
            return str(installed_exe)
    local_app_data = Path(local_app_data or os.getenv('LOCALAPPDATA', Path.home()))
    home = Path(home or Path.home())
    candidates = [home / '.codex' / 'packages' / 'standalone' / 'current' / 'bin' / 'codex.exe', local_app_data / 'Programs' / 'OpenAI' / 'Codex' / 'bin' / 'codex.exe']
    for candidate in candidates:
        if candidate.is_file(): return str(candidate)
    return (path_lookup or shutil.which)('codex')
