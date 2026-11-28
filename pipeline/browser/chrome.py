"""Cross-platform (x86_64 Chrome / Raspberry Pi 5 Chromium) persistent profile launcher."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

BROWSER_CANDIDATES = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")


def find_browser_binary(preferred: str | None = None) -> str:
    """Locate an installed Chromium or Google Chrome executable."""
    if preferred:
        found = shutil.which(preferred)
        if found:
            return found
        raise FileNotFoundError(f"Requested browser binary not found: {preferred}")
    for candidate in BROWSER_CANDIDATES:
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError(
        f"No Chromium/Chrome binary found on PATH. Checked: {', '.join(BROWSER_CANDIDATES)}"
    )


@dataclass(frozen=True)
class ChromeLaunchOptions:
    profile_dir: Path
    urls: list[str]
    remote_debugging_port: int | None = None
    headless: bool = False
    binary: str | None = None


def build_chrome_command(options: ChromeLaunchOptions) -> list[str]:
    """Build a Chromium/Chrome launch command with a persistent user-data-dir.

    Uses ``--password-store=basic`` consistently so cookies created during manual
    login are always decryptable by Playwright and headless/Pi 5 sessions without
    GNOME Keyring v11/v10 mismatches.
    """
    binary = find_browser_binary(options.binary)
    options.profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        binary,
        f"--user-data-dir={options.profile_dir.resolve()}",
        "--password-store=basic",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if options.remote_debugging_port is not None:
        cmd.append(f"--remote-debugging-port={options.remote_debugging_port}")
    if options.headless:
        cmd.append("--headless=new")
    cmd.extend(options.urls)
    return cmd


def playwright_persistent_kwargs(
    profile_dir: Path,
    headless: bool = False,
    binary: str | None = None,
) -> dict[str, object]:
    """Return consistent kwargs for Playwright ``launch_persistent_context``."""
    profile_dir.mkdir(parents=True, exist_ok=True)
    return {
        "user_data_dir": str(profile_dir.resolve()),
        "executable_path": find_browser_binary(binary),
        "headless": headless,
        "ignore_default_args": ["--enable-automation"],
        "args": [
            "--password-store=basic",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    }


def launch_chrome(options: ChromeLaunchOptions) -> subprocess.Popen[bytes]:
    """Launch Chrome/Chromium with a persistent profile detached in the background."""
    cmd = build_chrome_command(options)
    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
