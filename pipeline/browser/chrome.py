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
    """Build a Chromium/Chrome launch command with a persistent user-data-dir."""
    binary = find_browser_binary(options.binary)
    options.profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        binary,
        f"--user-data-dir={options.profile_dir.resolve()}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if options.remote_debugging_port is not None:
        cmd.append(f"--remote-debugging-port={options.remote_debugging_port}")
    if options.headless:
        cmd.append("--headless=new")
    cmd.extend(options.urls)
    return cmd


def launch_chrome(options: ChromeLaunchOptions) -> subprocess.Popen[bytes]:
    """Launch Chrome/Chromium with a persistent profile detached in the background."""
    cmd = build_chrome_command(options)
    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
