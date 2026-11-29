"""Cross-platform publishing orchestrator (YouTube + X; Instagram ready to plug in)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from pipeline.accounts import AccountsConfig
from pipeline.config import JobManifest
from pipeline.publish.x_poster import (
    XPostPayload,
    build_x_post,
    open_x_composer,
    post_via_browser,
)
from pipeline.publish.youtube import (
    YouTubePublishPayload,
    build_youtube_payload,
    open_youtube_studio,
    upload_via_api,
    upload_via_browser,
)

__all__ = [
    "PublishSummary",
    "YouTubePublishPayload",
    "XPostPayload",
    "publish_job",
]


@dataclass(frozen=True)
class PublishSummary:
    youtube_payload: YouTubePublishPayload
    x_payload: XPostPayload
    youtube_url: str | None
    x_post_url: str | None
    mode: str


def _load_channel_playlists(channel_config_path: Path) -> dict[str, str]:
    if not channel_config_path.exists():
        return {}
    with channel_config_path.open("r", encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}
    return {str(k): str(v) for k, v in (raw.get("playlists", {}) or {}).items()}


def publish_job(
    job: JobManifest,
    accounts: AccountsConfig,
    output_dir: Path,
    channel_config_path: Path,
    mode: str = "dry-run",
    privacy_status: str = "unlisted",
    headless: bool = False,
) -> PublishSummary:
    """Publish (or preview) a rendered job to YouTube and X.

    Modes:
      - ``dry-run``: Build and return payloads without uploading or opening browsers.
      - ``browser``: Open manual YouTube Studio and X composer tabs in persistent Chrome profiles.
      - ``playwright``: Fully automated YouTube Studio upload (100% wait) + X home-composer video+link post.
      - ``api``: Upload to YouTube via Data API v3, then auto-post 9:16 Short + YouTube link to X via Playwright.
    """
    primary_candidates = [
        output_dir / f"{job.job_id}_pomodoro.mp4",
        output_dir / f"{job.job_id}_long.mp4",
    ]
    video_path = next((p for p in primary_candidates if p.exists()), primary_candidates[-1])
    short_candidate = output_dir / f"{job.job_id}_short.mp4"
    short_media = short_candidate if short_candidate.exists() else None
    tracklist_path = output_dir / "tracklist.txt"
    thumb_path = (output_dir.parent / job.thumbnail) if job.thumbnail else None

    playlists = _load_channel_playlists(channel_config_path)
    yt_payload = build_youtube_payload(
        job=job,
        video_path=video_path,
        channel_playlists=playlists,
        tracklist_path=tracklist_path,
        thumbnail_path=thumb_path,
        privacy_status=privacy_status,
    )

    youtube_url: str | None = None
    x_post_url: str | None = None

    if mode == "api":
        youtube_url = upload_via_api(accounts.youtube, yt_payload)
        x_payload = build_x_post(job, youtube_url=youtube_url, media_path=short_media)
        x_post_url = post_via_browser(accounts.x_twitter, x_payload, headless=headless)
    elif mode == "playwright":
        youtube_url = upload_via_browser(accounts.youtube, yt_payload, headless=headless)
        x_payload = build_x_post(job, youtube_url=youtube_url, media_path=short_media)
        x_post_url = post_via_browser(accounts.x_twitter, x_payload, headless=headless)
    elif mode == "browser":
        open_youtube_studio(accounts.youtube)
        x_payload = build_x_post(job, youtube_url="", media_path=short_media)
        open_x_composer(accounts.x_twitter, x_payload)
    elif mode == "dry-run":
        x_payload = build_x_post(
            job,
            youtube_url="https://www.youtube.com/watch?v=DRY_RUN",
            media_path=short_media,
        )
    else:
        raise ValueError(
            f"Unsupported publish mode: {mode!r}. Use dry-run, browser, playwright, or api."
        )

    return PublishSummary(
        youtube_payload=yt_payload,
        x_payload=x_payload,
        youtube_url=youtube_url,
        x_post_url=x_post_url,
        mode=mode,
    )
