"""End-to-end ffmpeg rendering tests using tiny synthetic test media."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline.config import (
    AudioTrackSpec,
    JobManifest,
    PomodoroJobSpec,
    ShortsJobSpec,
    VideoProfilesConfig,
    resolve_config_path,
)
from pipeline.render import render_job
from pipeline.render.ffmpeg_utils import extract_last_frame, probe_media

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_synthetic_video(path: Path, color: str, duration: float, size: str = "640x360") -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s={size}:r=30:d={duration}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def _make_synthetic_audio(path: Path, freq: int, duration: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=44100:duration={duration}",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "ffmpeg and ffprobe are required for E2E render tests",
)
class TestRenderEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.profiles = VideoProfilesConfig.from_yaml(
            resolve_config_path(REPO_ROOT / "config", "video_profiles")
        )

    def test_pure_music_long_form_and_shorts_render(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "raw"
            tmp_dir = root / "tmp"
            out = root / "output"
            raw.mkdir()

            _make_synthetic_video(raw / "intro.mp4", "navy", duration=1.0)
            _make_synthetic_video(raw / "loop.mp4", "darkgreen", duration=2.0)
            _make_synthetic_audio(raw / "t1.wav", freq=440, duration=3.0)
            _make_synthetic_audio(raw / "t2.wav", freq=523, duration=3.0)

            job = JobManifest(
                job_id="e2e_pure_music",
                product_line="pure_music",
                status="draft",
                intro_video="raw/intro.mp4",
                loop_video="raw/loop.mp4",
                thumbnail=None,
                audio_tracks=[
                    AudioTrackSpec(file="raw/t1.wav", title="Track One"),
                    AudioTrackSpec(file="raw/t2.wav", title="Track Two"),
                ],
                pomodoro=PomodoroJobSpec(enabled=False),
                shorts=ShortsJobSpec(
                    enabled=True,
                    source_track_index=0,
                    start_seconds=0.5,
                    duration_seconds=2.0,
                    hook_text="Cozy Midnight Jazz",
                ),
                metadata={},
                source_path=root / "job.yaml",
            )

            result = render_job(job, self.profiles, raw, tmp_dir, out)
            self.assertTrue(result.primary_video.exists())
            self.assertIsNotNone(result.shorts_video)
            assert result.shorts_video is not None
            self.assertTrue(result.shorts_video.exists())
            self.assertTrue((out / "tracklist.txt").exists())

            long_info = probe_media(result.primary_video)
            self.assertEqual((long_info.width, long_info.height), (1920, 1080))
            self.assertEqual(long_info.video_codec, "h264")
            self.assertEqual(long_info.audio_codec, "aac")
            # 3s + 3s minus clamped crossfade (1.2s) = ~4.8s
            self.assertGreater(long_info.duration, 4.0)
            self.assertLess(long_info.duration, 5.5)

            short_info = probe_media(result.shorts_video)
            self.assertEqual((short_info.width, short_info.height), (1080, 1920))
            self.assertEqual(short_info.video_codec, "h264")
            self.assertGreater(short_info.duration, 1.5)
            self.assertLess(short_info.duration, 2.5)

    def test_pomodoro_render(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "raw"
            tmp_dir = root / "tmp"
            out = root / "output"
            raw.mkdir()

            _make_synthetic_video(raw / "loop.mp4", "darkslategray", duration=2.0)
            _make_synthetic_audio(raw / "study.wav", freq=330, duration=3.0)

            job = JobManifest(
                job_id="e2e_pomodoro",
                product_line="pomodoro",
                status="draft",
                intro_video=None,
                loop_video="raw/loop.mp4",
                thumbnail=None,
                audio_tracks=[AudioTrackSpec(file="raw/study.wav", title="Study Flow")],
                pomodoro=PomodoroJobSpec(
                    enabled=True,
                    focus_minutes=0.05,  # 3s
                    break_minutes=0.05,  # 3s
                    cycles=1,
                ),
                shorts=ShortsJobSpec(enabled=False),
                metadata={},
                source_path=root / "job.yaml",
            )

            result = render_job(job, self.profiles, raw, tmp_dir, out)
            self.assertTrue(result.primary_video.exists())
            self.assertIsNone(result.shorts_video)
            self.assertEqual(result.chapters, ["00:00 Focus 1/1", "00:03 Break 1/1"])

            info = probe_media(result.primary_video)
            self.assertEqual((info.width, info.height), (1920, 1080))
            self.assertGreater(info.duration, 5.5)
            self.assertLess(info.duration, 6.5)

    def test_extract_last_frame_for_intro_loop_continuity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intro = root / "intro.mp4"
            _make_synthetic_video(intro, "navy", duration=1.0)
            frame_out = extract_last_frame(intro, root / "last_frame.png")
            self.assertTrue(frame_out.exists())
            self.assertGreater(frame_out.stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
