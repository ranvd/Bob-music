"""Unit tests for accounts loader, browser Chrome/Flow intake (B), and YouTube/X publishers (A)."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from pipeline.accounts import AccountsConfig
from pipeline.browser.chrome import (
    ChromeLaunchOptions,
    build_chrome_command,
    playwright_persistent_kwargs,
)
from pipeline.browser.flow import (
    IMAGE_EXTENSIONS,
    extract_or_move_download,
    ingest_downloads,
    resolve_generation_prompts,
)
from pipeline.config import JobManifest
from pipeline.publish import publish_job
from pipeline.publish.x_poster import X_MAX_CHARS, build_x_post
from pipeline.publish.youtube import build_youtube_payload, render_description

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestAccountsAndBrowser(unittest.TestCase):
    def test_accounts_loader_masks_secrets_in_repr(self) -> None:
        accounts = AccountsConfig.from_yaml(
            REPO_ROOT / "config" / "accounts.example.yaml", repo_root=REPO_ROOT
        )
        self.assertGreaterEqual(len(accounts.google_ultra_accounts), 1)
        self.assertNotIn("REPLACE_WITH_PASSWORD", repr(accounts))
        # ADR 0001 invariant: unified ameiro_channel profile across YouTube, X, Instagram
        expected_channel = REPO_ROOT / "browser_profiles" / "ameiro_channel"
        self.assertEqual(accounts.youtube.chromium_profile_dir, expected_channel)
        self.assertEqual(accounts.x_twitter.chromium_profile_dir, expected_channel)
        self.assertEqual(accounts.instagram.chromium_profile_dir, expected_channel)
        self.assertNotEqual(accounts.google_ultra_accounts[0].chromium_profile_dir, expected_channel)

    def test_accounts_defaults_to_ameiro_channel_when_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "accounts.yaml"
            p.write_text("youtube: {}\nx_twitter: {}\ninstagram: {}\n", encoding="utf-8")
            accounts = AccountsConfig.from_yaml(p, repo_root=Path(tmp))
            expected = Path(tmp) / "browser_profiles" / "ameiro_channel"
            self.assertEqual(accounts.youtube.chromium_profile_dir, expected)
            self.assertEqual(accounts.x_twitter.chromium_profile_dir, expected)
            self.assertEqual(accounts.instagram.chromium_profile_dir, expected)

    def test_build_chrome_command_uses_persistent_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile_dir = Path(tmp) / "ultra_1"
            cmd = build_chrome_command(
                ChromeLaunchOptions(
                    profile_dir=profile_dir,
                    urls=["https://labs.google/fx/tools/flow"],
                    remote_debugging_port=9222,
                    binary="python3",  # Use guaranteed-present executable for unit test
                )
            )
            self.assertTrue(profile_dir.exists())
            self.assertIn(f"--user-data-dir={profile_dir.resolve()}", cmd)
            self.assertIn("--password-store=basic", cmd)
            self.assertIn("--remote-debugging-port=9222", cmd)
            self.assertEqual(cmd[-1], "https://labs.google/fx/tools/flow")

            pw_kwargs = playwright_persistent_kwargs(profile_dir, binary="python3")
            self.assertIn("--password-store=basic", pw_kwargs["args"])
            self.assertIn("--enable-automation", pw_kwargs["ignore_default_args"])

    def test_ingest_downloads_maps_video_audio_image(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dl = tmp_path / "downloads"
            raw = tmp_path / "raw"
            dl.mkdir()
            (dl / "flow_intro_01.mp4").write_bytes(b"v1")
            (dl / "flow_loop_02.mp4").write_bytes(b"v2")
            (dl / "cover.png").write_bytes(b"img")
            (dl / "jazz_a.wav").write_bytes(b"a1")
            (dl / "jazz_b.wav").write_bytes(b"a2")
            (dl / "partial.mp4.crdownload").write_bytes(b"ignore")

            summary = ingest_downloads(dl, job, raw)
            self.assertEqual(summary.missing_assets, [])
            self.assertEqual(len(summary.copied_files), 5)
            self.assertTrue((raw / "intro.mp4").exists())
            self.assertTrue((raw / "loop.mp4").exists())
            self.assertTrue((raw / "thumbnail.png").exists())
            self.assertTrue((raw / "track_01.wav").exists())
            self.assertTrue((raw / "track_02.wav").exists())


class TestPublishYouTubeAndX(unittest.TestCase):
    def test_youtube_description_tracklist_and_placeholder_playlist(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            tracklist = Path(tmp) / "tracklist.txt"
            tracklist.write_text("00:00 Midnight Pour-Over\n03:10 Rain on Shibuya Glass\n", encoding="utf-8")
            rendered = render_description("Tracks:\n{{AUTO_TRACKLIST}}\nEnjoy!", tracklist)
            self.assertIn("00:00 Midnight Pour-Over", rendered)
            self.assertNotIn("{{AUTO_TRACKLIST}}", rendered)

            payload = build_youtube_payload(
                job=job,
                video_path=Path(tmp) / "out.mp4",
                channel_playlists={"pure_music": "PL_REPLACE_PURE_MUSIC_ID"},
                tracklist_path=tracklist,
            )
            self.assertIsNone(payload.playlist_id)
            self.assertIn("03:10 Rain on Shibuya Glass", payload.description)

    def test_x_post_respects_280_char_limit_and_preserves_url(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        url = "https://www.youtube.com/watch?v=abc12345678"
        payload = build_x_post(job, youtube_url=url)
        self.assertLessEqual(len(payload.text), X_MAX_CHARS)
        self.assertIn(url, payload.text)
        self.assertTrue(payload.intent_url.startswith("https://x.com/intent/tweet?text="))

    def test_publish_job_dry_run(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        accounts = AccountsConfig.from_yaml(
            REPO_ROOT / "config" / "accounts.example.yaml", repo_root=REPO_ROOT
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "output"
            out_dir.mkdir()
            summary = publish_job(
                job=job,
                accounts=accounts,
                output_dir=out_dir,
                channel_config_path=REPO_ROOT / "config" / "channel.example.yaml",
                mode="dry-run",
            )
            self.assertEqual(summary.mode, "dry-run")
            self.assertIsNone(summary.youtube_url)
            self.assertIsNone(summary.x_post_url)
            self.assertIn("DRY_RUN", summary.x_payload.text)

    def test_extract_zip_download_and_prompt_resolution(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        prompts = resolve_generation_prompts(job)
        self.assertIn("jazz", prompts["music"].lower())
        self.assertIn("anime", prompts["image"].lower())

        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / "flow.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("frame_01.jpg", b"FAKEJPEG")
            dest = extract_or_move_download(zpath, Path(tmp) / "thumbnail.png", IMAGE_EXTENSIONS)
            self.assertEqual(dest.read_bytes(), b"FAKEJPEG")
            self.assertFalse(zpath.exists())

    def test_publish_job_playwright_orchestration_passes_short_and_yt_url(self) -> None:
        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        accounts = AccountsConfig.from_yaml(
            REPO_ROOT / "config" / "accounts.example.yaml", repo_root=REPO_ROOT
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "output"
            out_dir.mkdir()
            short_mp4 = out_dir / f"{job.job_id}_short.mp4"
            short_mp4.write_bytes(b"SHORT")

            with (
                patch("pipeline.publish.upload_via_browser", return_value="https://youtu.be/TEST123") as mock_yt,
                patch("pipeline.publish.post_via_browser", return_value="https://x.com/AmeIroMusic") as mock_x,
            ):
                summary = publish_job(
                    job=job,
                    accounts=accounts,
                    output_dir=out_dir,
                    channel_config_path=REPO_ROOT / "config" / "channel.example.yaml",
                    mode="playwright",
                    privacy_status="public",
                )
                self.assertEqual(summary.youtube_url, "https://youtu.be/TEST123")
                self.assertEqual(summary.x_post_url, "https://x.com/AmeIroMusic")
                self.assertEqual(summary.x_payload.media_path, short_mp4)
                self.assertIn("https://youtu.be/TEST123", summary.x_payload.text)
                mock_yt.assert_called_once()
                mock_x.assert_called_once()


if __name__ == "__main__":
    unittest.main()
