"""Secure loader for git-ignored config/accounts.yaml (never logs secrets)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

UNIFIED_CHANNEL_PROFILE = "browser_profiles/ameiro_channel"


@dataclass(frozen=True)
class GoogleUltraAccount:
    id: str
    email: str
    password: str = field(repr=False)
    chromium_profile_dir: Path
    use_for: tuple[str, ...] = ()


@dataclass(frozen=True)
class YouTubeAccount:
    account_email: str
    password: str = field(repr=False)
    channel_id: str
    oauth_client_secrets_file: Path
    oauth_token_file: Path
    chromium_profile_dir: Path


@dataclass(frozen=True)
class XAccount:
    username: str
    email: str
    password: str = field(repr=False)
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    access_token: str = field(repr=False)
    access_token_secret: str = field(repr=False)
    chromium_profile_dir: Path

    @property
    def has_api_credentials(self) -> bool:
        return all([self.api_key, self.api_secret, self.access_token, self.access_token_secret])


@dataclass(frozen=True)
class InstagramAccount:
    username: str
    email: str
    password: str = field(repr=False)
    ig_business_account_id: str = ""
    facebook_page_access_token: str = field(default="", repr=False)
    chromium_profile_dir: Path = Path(UNIFIED_CHANNEL_PROFILE)


@dataclass(frozen=True)
class AccountsConfig:
    google_ultra_accounts: list[GoogleUltraAccount]
    youtube: YouTubeAccount
    x_twitter: XAccount
    instagram: InstagramAccount

    @classmethod
    def from_yaml(cls, path: Path, repo_root: Path | None = None) -> AccountsConfig:
        if not path.exists():
            raise FileNotFoundError(
                f"Accounts file not found: {path}. Copy config/accounts.example.yaml to {path}."
            )
        with path.open("r", encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}

        base = repo_root or Path.cwd()

        def _resolve(p: str, default: str) -> Path:
            candidate = Path(p or default)
            return candidate if candidate.is_absolute() else base / candidate

        ultra_list: list[GoogleUltraAccount] = []
        for idx, item in enumerate(raw.get("google_ultra_accounts", [])):
            acc_id = str(item.get("id") or f"ultra_{idx + 1}")
            ultra_list.append(
                GoogleUltraAccount(
                    id=acc_id,
                    email=str(item.get("email", "")),
                    password=str(item.get("password", "")),
                    chromium_profile_dir=_resolve(
                        str(item.get("chromium_profile_dir", "")),
                        f"browser_profiles/{acc_id}",
                    ),
                    use_for=tuple(str(u) for u in item.get("use_for", [])),
                )
            )

        yt = raw.get("youtube", {}) or {}
        youtube = YouTubeAccount(
            account_email=str(yt.get("account_email", "")),
            password=str(yt.get("password", "")),
            channel_id=str(yt.get("channel_id", "")),
            oauth_client_secrets_file=_resolve(
                str(yt.get("oauth_client_secrets_file", "")),
                "config/client_secret_youtube.json",
            ),
            oauth_token_file=_resolve(
                str(yt.get("oauth_token_file", "")),
                "config/youtube_token.json",
            ),
            chromium_profile_dir=_resolve(
                str(yt.get("chromium_profile_dir", "")),
                UNIFIED_CHANNEL_PROFILE,
            ),
        )

        x_raw = raw.get("x_twitter", {}) or {}
        x_twitter = XAccount(
            username=str(x_raw.get("username", "")),
            email=str(x_raw.get("email", "")),
            password=str(x_raw.get("password", "")),
            api_key=str(x_raw.get("api_key", "")),
            api_secret=str(x_raw.get("api_secret", "")),
            access_token=str(x_raw.get("access_token", "")),
            access_token_secret=str(x_raw.get("access_token_secret", "")),
            chromium_profile_dir=_resolve(
                str(x_raw.get("chromium_profile_dir", "")),
                UNIFIED_CHANNEL_PROFILE,
            ),
        )

        ig_raw = raw.get("instagram", {}) or {}
        instagram = InstagramAccount(
            username=str(ig_raw.get("username", "")),
            email=str(ig_raw.get("email", "")),
            password=str(ig_raw.get("password", "")),
            ig_business_account_id=str(ig_raw.get("ig_business_account_id", "")),
            facebook_page_access_token=str(ig_raw.get("facebook_page_access_token", "")),
            chromium_profile_dir=_resolve(
                str(ig_raw.get("chromium_profile_dir", "")),
                UNIFIED_CHANNEL_PROFILE,
            ),
        )

        return cls(
            google_ultra_accounts=ultra_list,
            youtube=youtube,
            x_twitter=x_twitter,
            instagram=instagram,
        )

    def get_ultra_account(self, account_id: str | None = None) -> GoogleUltraAccount:
        if not self.google_ultra_accounts:
            raise ValueError("No google_ultra_accounts configured in accounts.yaml")
        if account_id is None:
            return self.google_ultra_accounts[0]
        for acc in self.google_ultra_accounts:
            if acc.id == account_id:
                return acc
        available = ", ".join(a.id for a in self.google_ultra_accounts)
        raise KeyError(f"Unknown Google Ultra account '{account_id}'. Available: {available}")
