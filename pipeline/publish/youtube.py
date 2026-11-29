"""YouTube publisher: YouTube Data API v3 and Playwright YouTube Studio automation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pipeline.accounts import YouTubeAccount
from pipeline.browser.chrome import (
    ChromeLaunchOptions,
    launch_chrome,
    playwright_persistent_kwargs,
)
from pipeline.config import JobManifest

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
YOUTUBE_STUDIO_UPLOAD_URL = "https://studio.youtube.com/"

VISIBILITY_RADIO_MAP = {
    "public": "PUBLIC",
    "unlisted": "UNLISTED",
    "private": "PRIVATE",
}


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
            "Download OAuth Desktop credentials from Google Cloud Console or use playwright mode."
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


def upload_via_browser(
    account: YouTubeAccount,
    payload: YouTubePublishPayload,
    headless: bool = False,
    upload_timeout_seconds: int = 300,
) -> str:
    """Upload and publish a video via Playwright on YouTube Studio, waiting for 100% upload."""
    if not payload.video_path.exists():
        raise FileNotFoundError(f"Video file not found for upload: {payload.video_path}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for browser publishing. Install with: pip install playwright"
        ) from exc

    radio_name = VISIBILITY_RADIO_MAP.get(payload.privacy_status.lower(), "UNLISTED")
    yt_url = ""

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            **playwright_persistent_kwargs(account.chromium_profile_dir, headless=headless),
            viewport={"width": 1366, "height": 860},
        )
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(YOUTUBE_STUDIO_UPLOAD_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4500)

            create_btn = page.locator('#create-icon, ytcp-button#create-icon, button[aria-label*="Create" i]').first
            create_btn.click()
            page.wait_for_timeout(900)
            page.get_by_text("Upload videos", exact=False).first.click()
            page.wait_for_timeout(1500)

            page.locator('input[type="file"]').first.set_input_files(str(payload.video_path))
            page.wait_for_timeout(6000)

            # Wait for 100% upload before publishing so closing the tab never aborts the transfer
            for _ in range(max(1, upload_timeout_seconds // 5)):
                if "Uploading " not in page.locator("body").inner_text():
                    break
                page.wait_for_timeout(5000)

            textboxes = page.locator('#textbox[contenteditable="true"]')
            if textboxes.count() >= 1:
                textboxes.nth(0).click()
                page.keyboard.press("Control+A")
                page.keyboard.insert_text(payload.title)
                page.wait_for_timeout(400)
            if textboxes.count() >= 2:
                textboxes.nth(1).click()
                page.keyboard.press("Control+A")
                page.keyboard.insert_text(payload.description)
                page.wait_for_timeout(400)

            not_kids = page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').first
            if not_kids.count() > 0:
                not_kids.scroll_into_view_if_needed()
                not_kids.click()
                page.wait_for_timeout(400)

            # Optional custom thumbnail upload (skipped gracefully if channel awaits verification)
            if payload.thumbnail_path and payload.thumbnail_path.exists():
                thumb_input = page.locator('input#file-loader[type="file"][accept*="image"]').first
                if thumb_input.count() > 0:
                    try:
                        thumb_input.set_input_files(str(payload.thumbnail_path))
                        page.wait_for_timeout(1000)
                    except Exception:
                        pass

            # Optional playlist assignment when a real playlist_id is configured
            if payload.playlist_id:
                pl_trigger = page.locator('ytcp-text-dropdown-trigger[label*="Playlists" i], ytcp-video-metadata-playlists ytcp-dropdown-trigger').first
                if pl_trigger.count() > 0 and pl_trigger.is_visible():
                    try:
                        pl_trigger.click()
                        page.wait_for_timeout(800)
                        cb = page.locator(f'ytcp-checkbox-lit[id*="{payload.playlist_id}"], label:has-text("{payload.playlist_id}")').first
                        if cb.count() > 0:
                            cb.click()
                            page.wait_for_timeout(400)
                        done_pl = page.locator('ytcp-button.done-button, button:has-text("Done")').first
                        if done_pl.count() > 0 and done_pl.is_visible():
                            done_pl.click()
                            page.wait_for_timeout(500)
                    except Exception:
                        pass

            video_link = page.locator('a[href*="youtu.be/"], a[href*="youtube.com/watch"]').first
            if video_link.count() > 0:
                yt_url = (video_link.get_attribute("href") or "").strip()

            # Extract video ID and finish visibility via edit page if Next button is hidden
            next_btn = page.locator('ytcp-button#next-button:visible, button:visible:has-text("Next")').first
            if next_btn.count() > 0:
                for _ in range(3):
                    if next_btn.count() > 0 and next_btn.is_visible():
                        next_btn.click()
                        page.wait_for_timeout(1200)
                pub_radio = page.locator(f'tp-yt-paper-radio-button[name="{radio_name}"]').first
                if pub_radio.count() > 0:
                    pub_radio.click()
                    page.wait_for_timeout(600)
                page.locator('ytcp-button#done-button:visible, button:visible:has-text("Publish"), button:visible:has-text("Save")').first.click()
                page.wait_for_timeout(5000)
            elif yt_url:
                video_id = yt_url.rstrip("/").split("/")[-1].split("v=")[-1]
                page.goto(f"https://studio.youtube.com/video/{video_id}/edit", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)
                page.locator('ytcp-video-metadata-visibility, #visibility-container').first.click()
                page.wait_for_timeout(1000)
                page.locator(f'tp-yt-paper-radio-button[name="{radio_name}"]').first.click()
                page.wait_for_timeout(500)
                page.locator('#save-button, #done-button, button:has-text("Done")').first.click()
                page.wait_for_timeout(800)
                page.locator('#save').first.click()
                page.wait_for_timeout(4000)
        finally:
            ctx.close()

    if not yt_url:
        raise RuntimeError("YouTube Studio upload finished without capturing a video URL")
    return yt_url


def open_youtube_studio(account: YouTubeAccount) -> str:
    """Open YouTube Studio in the channel's persistent Chrome/Chromium profile."""
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=account.chromium_profile_dir,
            urls=[YOUTUBE_STUDIO_UPLOAD_URL],
        )
    )
    return YOUTUBE_STUDIO_UPLOAD_URL
