"""X (Twitter) publisher: composes and posts video+link funnel updates via home composer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from pipeline.accounts import XAccount
from pipeline.browser.chrome import (
    ChromeLaunchOptions,
    launch_chrome,
    playwright_persistent_kwargs,
)
from pipeline.config import JobManifest

X_HOME_URL = "https://x.com/home"
X_INTENT_BASE = "https://x.com/intent/tweet?text="
X_MAX_CHARS = 280


@dataclass(frozen=True)
class XPostPayload:
    text: str
    intent_url: str
    media_path: Path | None = None


def build_x_post(
    job: JobManifest,
    youtube_url: str = "",
    media_path: Path | None = None,
) -> XPostPayload:
    """Format an X post with hashtags and YouTube link within 280 characters."""
    x_meta = job.metadata.get("x_post", {}) or {}
    base_text = str(x_meta.get("text", "")).strip()
    hashtags = " ".join(str(tag).strip() for tag in x_meta.get("hashtags", []) if str(tag).strip())

    parts = [p for p in (base_text, youtube_url.strip(), hashtags) if p]
    combined = "\n".join(parts)

    if len(combined) > X_MAX_CHARS:
        suffix = "\n".join(p for p in (youtube_url.strip(), hashtags) if p)
        allowance = max(0, X_MAX_CHARS - len(suffix) - 2)
        trimmed = (base_text[: max(0, allowance - 1)].rstrip() + "…") if allowance > 1 else ""
        combined = "\n".join(p for p in (trimmed, suffix) if p)[:X_MAX_CHARS]

    return XPostPayload(
        text=combined,
        intent_url=f"{X_INTENT_BASE}{quote(combined)}",
        media_path=media_path,
    )


def post_via_browser(
    account: XAccount,
    payload: XPostPayload,
    headless: bool = False,
) -> str:
    """Post text + optional 9:16 video clip together using X's main home composer."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for automated X posting. Install with: pip install playwright"
        ) from exc

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            **playwright_persistent_kwargs(account.chromium_profile_dir, headless=headless),
            viewport={"width": 1366, "height": 860},
        )
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(X_HOME_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4500)

            # Use the main home composer directly so text and video attach to the exact same post
            composer = page.locator('[data-testid="tweetTextarea_0"], [role="textbox"][aria-label*="Post" i]').first
            composer.wait_for(state="visible", timeout=20000)
            composer.click()
            page.keyboard.insert_text(payload.text)
            page.wait_for_timeout(500)

            if payload.media_path is not None and payload.media_path.exists():
                file_input = page.locator('input[data-testid="fileInput"], input[type="file"]').first
                file_input.set_input_files(str(payload.media_path))
                # Wait for video upload & processing before posting
                for sec in range(0, 60, 5):
                    page.wait_for_timeout(5000)
                    pb = page.locator('[role="progressbar"]').count()
                    if pb == 0 and sec >= 5:
                        break

            post_btn = page.locator('[data-testid="tweetButtonInline"]').first
            if post_btn.count() == 0 or not post_btn.is_visible():
                post_btn = page.get_by_role("button", name="Post", exact=True).last
            post_btn.click()
            page.wait_for_timeout(6000)
        finally:
            ctx.close()

    handle = account.username.lstrip("@")
    return f"https://x.com/{handle}" if handle else X_HOME_URL


def open_x_composer(account: XAccount, payload: XPostPayload) -> str:
    """Open X's pre-filled post composer in the persistent Chrome/Chromium profile."""
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=account.chromium_profile_dir,
            urls=[payload.intent_url],
        )
    )
    return payload.intent_url
