"""YouTube publisher: YouTube Data API v3 uploader with browser Studio fallback."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pipeline.accounts import YouTubeAccount
from pipeline.browser.chrome import ChromeLaunchOptions, launch_chrome
from pipeline.config import JobManifest

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]
YOUTUBE_STUDIO_UPLOAD_URL = "https://studio.youtube.com/"


@dataclass(frozen=True)
class YouTubePublishPayload:
    title: str
    description: str
    tags: list[str]
    playlist_id: str | None
    video_path: Path
    thumbnail_path: Path | None
    privacy_status: str = "unlisted"


def render_description(raw_description: str, tracklist_path: Path | None) -> str:
    """Expand {{AUTO_TRACKLIST}} placeholder using the rendered tracklist.txt."""
    tracklist = ""
    if tracklist_path is not None and tracklist_path.exists():
        tracklist = tracklist_path.read_text(encoding="utf-8").strip()
    if "{{AUTO_TRACKLIST}}" in raw_description:
        return raw_description.replace("{{AUTO_TRACKLIST}}", tracklist)
    return raw_description


def build_youtube_payload(
    job: JobManifest,
    video_path: Path,
    channel_playlists: dict[str, str],
    tracklist_path: Path | None = None,
    thumbnail_path: Path | None = None,
    privacy_status: str = "unlisted",
) -> YouTubePublishPayload:
    yt_meta: dict[str, Any] = job.metadata.get("youtube", {}) or {}
    title = str(yt_meta.get("title") or job.job_id)
    description = render_description(str(yt_meta.get("description", "")), tracklist_path)
    tags = [str(t) for t in yt_meta.get("tags", [])]
    playlist_key = str(yt_meta.get("playlist") or job.product_line)
    playlist_id = channel_playlists.get(playlist_key)
    if playlist_id and playlist_id.startswith("PL_REPLACE_"):
        playlist_id = None
    return YouTubePublishPayload(
        title=title,
        description=description,
        tags=tags,
        playlist_id=playlist_id,
        video_path=video_path,
        thumbnail_path=thumbnail_path,
        privacy_status=privacy_status,
    )


def upload_via_api(account: YouTubeAccount, payload: YouTubePublishPayload) -> str:
    """Upload a video via YouTube Data API v3 and optionally attach to a playlist."""
    if not payload.video_path.exists():
        raise FileNotFoundError(f"Video file not found for upload: {payload.video_path}")
    if not account.oauth_client_secrets_file.exists():
        raise FileNotFoundError(
            f"YouTube OAuth client secrets not found: {account.oauth_client_secrets_file}. "
            "Download OAuth Desktop credentials from Google Cloud Console or use browser Studio mode."
        )
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "YouTube API libraries not installed. Install with: "
            "pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    creds = None
    if account.oauth_token_file.exists():
        creds = Credentials.from_authorized_user_file(str(account.oauth_token_file), YOUTUBE_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(account.oauth_client_secrets_file), YOUTUBE_SCOPES
            )
            creds = flow.run_local_server(port=0)
        account.oauth_token_file.parent.mkdir(parents=True, exist_ok=True)
        account.oauth_token_file.write_text(creds.to_json(), encoding="utf-8")

    service = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": payload.title,
            "description": payload.description,
            "tags": payload.tags,
            "categoryId": "10",  # Music
        },
        "status": {
            "privacyStatus": payload.privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(payload.video_path), chunksize=-1, resumable=True)
    response = service.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = response["id"]

    if payload.thumbnail_path and payload.thumbnail_path.exists():
        service.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(payload.thumbnail_path)),
        ).execute()

    if payload.playlist_id:
        service.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": payload.playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()

    return f"https://www.youtube.com/watch?v={video_id}"


def open_youtube_studio(account: YouTubeAccount) -> str:
    """Open YouTube Studio in the channel's persistent Chrome/Chromium profile."""
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=account.chromium_profile_dir,
            urls=[YOUTUBE_STUDIO_UPLOAD_URL],
        )
    )
    return YOUTUBE_STUDIO_UPLOAD_URL
