"""Command-line entrypoint for browser sessions, generation, rendering, publishing, and archiving."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline.accounts import AccountsConfig
from pipeline.browser.chrome import ChromeLaunchOptions, launch_chrome
from pipeline.browser.flow import generate_job_assets, ingest_downloads, open_flow_session
from pipeline.config import (
    JobManifest,
    StorageConfig,
    VideoProfilesConfig,
    resolve_config_path,
)
from pipeline.publish import publish_job
from pipeline.render import render_job
from pipeline.storage.gdrive import StorageManager


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bob-pipeline",
        description="End-to-end generation, rendering, publishing, and archival CLI for AmeIro / Bob.",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=Path("config"),
        help="Directory containing channel/storage/video_profiles/accounts YAML files",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a job.yaml manifest")
    p_val.add_argument("job_file", type=Path)

    p_login = sub.add_parser(
        "browser-login",
        help="Open persistent Chrome profile for one-time sign-in (flow, channel, youtube, x, instagram)",
    )
    p_login.add_argument("target", choices=["flow", "channel", "youtube", "x", "instagram"])
    p_login.add_argument("--ultra-id", default=None, help="Google Ultra account id (for flow)")

    p_gen = sub.add_parser(
        "generate",
        help="Auto-generate Flow Music audio and Google Flow keyframe/intro/loop via Playwright",
    )
    p_gen.add_argument("job_file", type=Path)
    p_gen.add_argument("--ultra-id", default=None, help="Google Ultra account id (default: first)")
    p_gen.add_argument("--headless", action="store_true", help="Run browser headless")

    p_ingest = sub.add_parser(
        "browser-ingest",
        help="Ingest manually downloaded Flow/Flow Music files into a job's local raw/ folder",
    )
    p_ingest.add_argument("job_file", type=Path)
    p_ingest.add_argument(
        "--downloads-dir",
        type=Path,
        default=Path.home() / "Downloads",
        help="Browser downloads directory (default: ~/Downloads)",
    )

    p_ren = sub.add_parser("render", help="Render long-form / Pomodoro and Shorts for a job")
    p_ren.add_argument("job_file", type=Path)

    p_pub = sub.add_parser("publish", help="Publish or preview a rendered job to YouTube & X")
    p_pub.add_argument("job_file", type=Path)
    p_pub.add_argument(
        "--mode",
        choices=["dry-run", "browser", "playwright", "api"],
        default="dry-run",
        help="Publishing mode (default: dry-run)",
    )
    p_pub.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="unlisted",
        help="YouTube privacy status (default: unlisted)",
    )
    p_pub.add_argument("--headless", action="store_true", help="Run Playwright headless")

    p_all = sub.add_parser(
        "run-all",
        help="End-to-end pipeline: generate -> render -> publish (and optional --archive)",
    )
    p_all.add_argument("job_file", type=Path)
    p_all.add_argument("--ultra-id", default=None)
    p_all.add_argument(
        "--publish-mode",
        choices=["dry-run", "browser", "playwright", "api"],
        default="playwright",
    )
    p_all.add_argument("--privacy", choices=["private", "unlisted", "public"], default="public")
    p_all.add_argument("--archive", action="store_true", help="Archive to Google Drive via rclone after publish")
    p_all.add_argument("--headless", action="store_true")

    p_arc = sub.add_parser("archive", help="Archive rendered job to Google Drive via rclone")
    p_arc.add_argument("job_file", type=Path)
    p_arc.add_argument("--keep-local", action="store_true", help="Do not purge Pi 5 local scratch")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "browser-login":
        accounts = AccountsConfig.from_yaml(resolve_config_path(args.config_dir, "accounts"))
        if args.target == "flow":
            ultra = accounts.get_ultra_account(args.ultra_id)
            urls = open_flow_session(ultra.chromium_profile_dir)
            print(f"Opened Flow session ({ultra.id}) in {ultra.chromium_profile_dir}: {urls}")
        elif args.target == "channel":
            urls = ["https://studio.youtube.com/", "https://x.com/home", "https://www.instagram.com/"]
            launch_chrome(
                ChromeLaunchOptions(
                    profile_dir=accounts.youtube.chromium_profile_dir,
                    urls=urls,
                )
            )
            print(f"Opened unified AmeIro channel session in {accounts.youtube.chromium_profile_dir}")
        elif args.target == "youtube":
            launch_chrome(
                ChromeLaunchOptions(
                    profile_dir=accounts.youtube.chromium_profile_dir,
                    urls=["https://studio.youtube.com/"],
                )
            )
            print(f"Opened YouTube Studio in {accounts.youtube.chromium_profile_dir}")
        elif args.target == "x":
            launch_chrome(
                ChromeLaunchOptions(
                    profile_dir=accounts.x_twitter.chromium_profile_dir,
                    urls=["https://x.com/home"],
                )
            )
            print(f"Opened X in {accounts.x_twitter.chromium_profile_dir}")
        elif args.target == "instagram":
            launch_chrome(
                ChromeLaunchOptions(
                    profile_dir=accounts.instagram.chromium_profile_dir,
                    urls=["https://www.instagram.com/"],
                )
            )
            print(f"Opened Instagram in {accounts.instagram.chromium_profile_dir}")
        return 0

    job = JobManifest.from_yaml(args.job_file)
    storage_cfg = StorageConfig.from_yaml(resolve_config_path(args.config_dir, "storage"))
    profiles_cfg = VideoProfilesConfig.from_yaml(
        resolve_config_path(args.config_dir, "video_profiles")
    )

    if args.command == "validate":
        profile_key = "pomodoro" if job.pomodoro.enabled else job.product_line
        profiles_cfg.get_profile(profile_key)
        print(f"OK: job={job.job_id} profile={profile_key} tracks={len(job.audio_tracks)}")
        return 0

    storage = StorageManager(storage_cfg)

    if args.command == "generate":
        accounts = AccountsConfig.from_yaml(resolve_config_path(args.config_dir, "accounts"))
        ultra = accounts.get_ultra_account(args.ultra_id)
        dirs = storage.prepare_job_workspace(job.job_id)
        gen = generate_job_assets(job, ultra.chromium_profile_dir, dirs["raw"], headless=args.headless)
        print(f"Generated audio: {[p.name for p in gen.audio_files]}")
        print(f"Generated visuals: thumb={gen.thumbnail}, intro={gen.intro_video}, loop={gen.loop_video}")
        return 0

    if args.command == "browser-ingest":
        dirs = storage.prepare_job_workspace(job.job_id)
        summary = ingest_downloads(args.downloads_dir, job, dirs["raw"])
        print(f"Copied {len(summary.copied_files)} file(s) into {dirs['raw']}")
        for path in summary.copied_files:
            print(f"  + {path.name}")
        if summary.missing_assets:
            print(f"Missing assets: {', '.join(summary.missing_assets)}")
        return 0

    if args.command == "render":
        dirs = storage.prepare_job_workspace(job.job_id)
        result = render_job(
            job=job,
            profiles_cfg=profiles_cfg,
            raw_dir=dirs["raw"],
            tmp_dir=dirs["tmp"],
            output_dir=dirs["output"],
        )
        print(f"Rendered primary: {result.primary_video} ({result.duration_seconds:.1f}s)")
        if result.shorts_video:
            print(f"Rendered short:   {result.shorts_video}")
        if result.chapters:
            print("Chapters:")
            for line in result.chapters:
                print(f"  {line}")
        return 0

    if args.command == "publish":
        accounts = AccountsConfig.from_yaml(resolve_config_path(args.config_dir, "accounts"))
        channel_path = resolve_config_path(args.config_dir, "channel")
        dirs = storage.prepare_job_workspace(job.job_id)
        summary = publish_job(
            job=job,
            accounts=accounts,
            output_dir=dirs["output"],
            channel_config_path=channel_path,
            mode=args.mode,
            privacy_status=args.privacy,
            headless=args.headless,
        )
        print(f"Publish mode: {summary.mode}")
        print(f"YouTube title: {summary.youtube_payload.title}")
        if summary.youtube_url:
            print(f"YouTube URL:   {summary.youtube_url}")
        if summary.x_post_url:
            print(f"X profile:     {summary.x_post_url}")
        print("X post text:")
        print(summary.x_payload.text)
        return 0

    if args.command == "run-all":
        accounts = AccountsConfig.from_yaml(resolve_config_path(args.config_dir, "accounts"))
        channel_path = resolve_config_path(args.config_dir, "channel")
        ultra = accounts.get_ultra_account(args.ultra_id)
        dirs = storage.prepare_job_workspace(job.job_id)

        generate_job_assets(job, ultra.chromium_profile_dir, dirs["raw"], headless=args.headless)
        render_result = render_job(
            job=job,
            profiles_cfg=profiles_cfg,
            raw_dir=dirs["raw"],
            tmp_dir=dirs["tmp"],
            output_dir=dirs["output"],
        )
        summary = publish_job(
            job=job,
            accounts=accounts,
            output_dir=dirs["output"],
            channel_config_path=channel_path,
            mode=args.publish_mode,
            privacy_status=args.privacy,
            headless=args.headless,
        )
        print(f"Rendered: {render_result.primary_video} ({render_result.duration_seconds:.1f}s)")
        print(f"Published: youtube={summary.youtube_url} x={summary.x_post_url}")
        if args.archive:
            uri = storage.archive_job(job_id=job.job_id, manifest_path=args.job_file)
            print(f"Archived to: {uri}")
        return 0

    if args.command == "archive":
        uri = storage.archive_job(
            job_id=job.job_id,
            manifest_path=args.job_file,
            cleanup_local=False if args.keep_local else None,
        )
        print(f"Archived to: {uri}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
