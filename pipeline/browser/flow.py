"""Google Ultra AI (Flow & Flow Music) browser session & download intake helpers."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from pipeline.browser.chrome import ChromeLaunchOptions, launch_chrome
from pipeline.config import JobManifest

FLOW_VIDEO_URL = "https://labs.google/fx/tools/flow"
FLOW_MUSIC_URL = "https://labs.google/fx/tools/music-fx"

VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
AUDIO_EXTENSIONS = {".wav", ".flac", ".mp3", ".m4a", ".aac"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass(frozen=True)
class IntakeSummary:
    copied_files: list[Path]
    missing_assets: list[str]


def open_flow_session(
    profile_dir: Path,
    include_music: bool = True,
    remote_debugging_port: int | None = 9222,
) -> list[str]:
    """Open Flow (and optionally Flow Music) in a persistent Chrome/Chromium profile."""
    urls = [FLOW_VIDEO_URL]
    if include_music:
        urls.append(FLOW_MUSIC_URL)
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=profile_dir,
            urls=urls,
            remote_debugging_port=remote_debugging_port,
        )
    )
    return urls


def ingest_downloads(
    downloads_dir: Path,
    job: JobManifest,
    raw_dir: Path,
) -> IntakeSummary:
    """Copy matching media files from a browser downloads folder into a job's raw/ directory.

    Matches files either by exact target filename from job.yaml (e.g. `loop.mp4`, `track_01.wav`)
    or maps newest downloaded video/audio/image files when exact names are absent.
    """
    if not downloads_dir.exists():
        raise FileNotFoundError(f"Downloads directory does not exist: {downloads_dir}")
    raw_dir.mkdir(parents=True, exist_ok=True)

    candidates = sorted(
        (p for p in downloads_dir.iterdir() if p.is_file() and not p.name.endswith(".crdownload")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    by_name = {p.name: p for p in candidates}
    used: set[Path] = set()
    copied: list[Path] = []
    missing: list[str] = []

    def _assign(target_rel: str, allowed_exts: set[str]) -> None:
        target_name = Path(target_rel).name
        dest = raw_dir / target_name
        if dest.exists():
            return
        if target_name in by_name and by_name[target_name] not in used:
            src = by_name[target_name]
            shutil.copy2(src, dest)
            used.add(src)
            copied.append(dest)
            return
        for cand in candidates:
            if cand not in used and cand.suffix.lower() in allowed_exts:
                shutil.copy2(cand, dest)
                used.add(cand)
                copied.append(dest)
                return
        missing.append(target_name)

    if job.intro_video:
        _assign(job.intro_video, VIDEO_EXTENSIONS)
    _assign(job.loop_video, VIDEO_EXTENSIONS)
    if job.thumbnail:
        _assign(job.thumbnail, IMAGE_EXTENSIONS)
    for track in job.audio_tracks:
        _assign(track.file, AUDIO_EXTENSIONS)

    return IntakeSummary(copied_files=copied, missing_assets=missing)
