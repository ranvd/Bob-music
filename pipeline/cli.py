"""Command-line entrypoint for validating, rendering, and archiving jobs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline.config import (
    JobManifest,
    StorageConfig,
    VideoProfilesConfig,
    resolve_config_path,
)
from pipeline.render import render_job
from pipeline.storage.gdrive import StorageManager


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bob-pipeline",
        description="Render and archive cozy anime music & Pomodoro videos.",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=Path("config"),
        help="Directory containing storage.yaml and video_profiles.yaml (default: config)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a job.yaml manifest")
    p_val.add_argument("job_file", type=Path)

    p_ren = sub.add_parser("render", help="Render long-form / Pomodoro and Shorts for a job")
    p_ren.add_argument("job_file", type=Path)

    p_arc = sub.add_parser("archive", help="Archive rendered job to Google Drive via rclone")
    p_arc.add_argument("job_file", type=Path)
    p_arc.add_argument("--keep-local", action="store_true", help="Do not purge Pi 5 local scratch")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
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
