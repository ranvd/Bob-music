"""X (Twitter) publisher: composes traffic-funnel posts pointing back to YouTube."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from pipeline.accounts import XAccount
from pipeline.browser.chrome import ChromeLaunchOptions, launch_chrome
from pipeline.config import JobManifest

X_INTENT_BASE = "https://x.com/intent/tweet?text="
X_MAX_CHARS = 280


@dataclass(frozen=True)
class XPostPayload:
    text: str
    intent_url: str


def build_x_post(job: JobManifest, youtube_url: str = "") -> XPostPayload:
    """Format an X post with hashtags and YouTube link within 280 characters."""
    x_meta = job.metadata.get("x_post", {}) or {}
    base_text = str(x_meta.get("text", "")).strip()
    hashtags = " ".join(str(tag).strip() for tag in x_meta.get("hashtags", []) if str(tag).strip())

    parts = [p for p in (base_text, youtube_url.strip(), hashtags) if p]
    combined = "\n".join(parts)

    if len(combined) > X_MAX_CHARS:
        # Preserve URL and trim base_text cleanly
        suffix = "\n".join(p for p in (youtube_url.strip(), hashtags) if p)
        allowance = max(0, X_MAX_CHARS - len(suffix) - 2)
        trimmed = (base_text[: max(0, allowance - 1)].rstrip() + "…") if allowance > 1 else ""
        combined = "\n".join(p for p in (trimmed, suffix) if p)[:X_MAX_CHARS]

    return XPostPayload(text=combined, intent_url=f"{X_INTENT_BASE}{quote(combined)}")


def open_x_composer(account: XAccount, payload: XPostPayload) -> str:
    """Open X's pre-filled post composer in the persistent Chrome/Chromium profile."""
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=account.chromium_profile_dir,
            urls=[payload.intent_url],
        )
    )
    return payload.intent_url
