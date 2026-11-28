"""Unit tests for config loaders, chapter/Pomodoro math, and rclone StorageManager."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline.config import (
    JobManifest,
    StorageConfig,
    VideoProfilesConfig,
    resolve_config_path,
)
from pipeline.render.ffmpeg_utils import compute_chapters, format_timestamp
from pipeline.render.pomodoro import build_pomodoro_schedule
from pipeline.storage.gdrive import StorageManager

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestConfigAndMath(unittest.TestCase):
    def test_load_example_configs_and_template_job(self) -> None:
        storage_cfg = StorageConfig.from_yaml(
            resolve_config_path(REPO_ROOT / "config", "storage"), repo_root=REPO_ROOT
        )
        self.assertEqual(storage_cfg.rclone_remote, "gdrive")
        self.assertTrue(storage_cfg.cleanup_local_after_archive)

        profiles_cfg = VideoProfilesConfig.from_yaml(
            resolve_config_path(REPO_ROOT / "config", "video_profiles")
        )
        self.assertEqual(profiles_cfg.get_profile("pure_music").renderer, "long_form")
        self.assertEqual(profiles_cfg.get_profile("pomodoro").renderer, "pomodoro")
        self.assertEqual(profiles_cfg.get_profile("shorts").width, 1080)

        job = JobManifest.from_yaml(REPO_ROOT / "jobs" / "_template" / "job.yaml")
        self.assertEqual(job.product_line, "pure_music")
        self.assertEqual(len(job.audio_tracks), 2)

    def test_timestamp_and_chapter_computation(self) -> None:
        self.assertEqual(format_timestamp(0), "00:00")
        self.assertEqual(format_timestamp(125), "02:05")
        self.assertEqual(format_timestamp(3661), "1:01:01")

        chapters, total = compute_chapters(["A", "B", "C"], [100.0, 120.0, 80.0], 3.0)
        self.assertEqual([c.formatted for c in chapters], ["00:00 A", "01:37 B", "03:34 C"])
        self.assertAlmostEqual(total, 294.0)

    def test_pomodoro_schedule(self) -> None:
        segments, total = build_pomodoro_schedule(25, 5, 2)
        self.assertEqual(len(segments), 4)
        self.assertAlmostEqual(total, 3600.0)
        self.assertEqual(segments[0].label, "Focus 1/2")
        self.assertEqual(segments[1].label, "Break 1/2")


class TestStorageManager(unittest.TestCase):
    def test_archive_and_cleanup_with_mocked_rclone(self) -> None:
        recorded_cmds: list[list[str]] = []

        def fake_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            recorded_cmds.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = StorageConfig(
                scratch_dir=tmp_path / "scratch",
                mount_point=tmp_path / "mnt",
                cleanup_local_after_archive=True,
                rclone_remote="gdrive",
                gdrive_root="Bob_Media",
                library_music="Bob_Media/library/music",
                library_visuals="Bob_Media/library/visuals",
                library_sfx="Bob_Media/library/sfx",
                inbox="Bob_Media/inbox",
                archive="Bob_Media/archive",
                transfers=4,
            )
            mgr = StorageManager(cfg, runner=fake_runner)
            dirs = mgr.prepare_job_workspace("2026-12-01_test")
            (dirs["tmp"] / "intermediate.mp4").write_bytes(b"tmp")
            (dirs["output"] / "final.mp4").write_bytes(b"out")
            manifest = tmp_path / "job.yaml"
            manifest.write_text("job_id: 2026-12-01_test\n", encoding="utf-8")

            archive_uri = mgr.archive_job("2026-12-01_test", manifest_path=manifest)
            self.assertEqual(archive_uri, "gdrive:Bob_Media/archive/2026-12-01_test")
            self.assertEqual(len(recorded_cmds), 1)
            self.assertEqual(recorded_cmds[0][:2], ["rclone", "copy"])
            # Local scratch directory should be removed after archive
            self.assertFalse(dirs["root"].exists())

    def test_rejects_unsafe_job_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = StorageConfig(
                scratch_dir=Path(tmp),
                mount_point=Path(tmp),
                cleanup_local_after_archive=True,
                rclone_remote="gdrive",
                gdrive_root="Bob_Media",
                library_music="Bob_Media/library/music",
                library_visuals="Bob_Media/library/visuals",
                library_sfx="Bob_Media/library/sfx",
                inbox="Bob_Media/inbox",
                archive="Bob_Media/archive",
            )
            mgr = StorageManager(cfg)
            with self.assertRaises(ValueError):
                mgr.job_dir("../escape")


if __name__ == "__main__":
    unittest.main()
