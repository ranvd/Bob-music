"""Low-level ffmpeg / ffprobe helpers optimized for Raspberry Pi 5 (ARM64)."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pipeline.config import AudioTrackSpec, RenderDefaults


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int | None
    height: int | None
    video_codec: str | None
    audio_codec: str | None


@dataclass(frozen=True)
class ChapterEntry:
    start_seconds: float
    title: str

    @property
    def formatted(self) -> str:
        return f"{format_timestamp(self.start_seconds)} {self.title}"


def run_ffmpeg(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run an ffmpeg/ffprobe command and raise a clear error with stderr on failure."""
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Command failed ({exc.returncode}): {' '.join(cmd)}\n{exc.stderr}"
        ) from exc


def probe_media(path: Path) -> MediaInfo:
    """Inspect duration, dimensions, and codecs using ffprobe."""
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")
    res = run_ffmpeg(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    payload = json.loads(res.stdout)
    duration = float(payload.get("format", {}).get("duration", 0.0))
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    for stream in payload.get("streams", []):
        codec_type = stream.get("codec_type")
        if codec_type == "video" and video_codec is None:
            video_codec = stream.get("codec_name")
            width = int(stream["width"]) if stream.get("width") else None
            height = int(stream["height"]) if stream.get("height") else None
        elif codec_type == "audio" and audio_codec is None:
            audio_codec = stream.get("codec_name")
    return MediaInfo(
        duration=duration,
        width=width,
        height=height,
        video_codec=video_codec,
        audio_codec=audio_codec,
    )


def format_timestamp(seconds: float) -> str:
    """Format seconds into YouTube chapter timestamp (MM:SS or H:MM:SS)."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def compute_chapters(
    track_titles: list[str],
    track_durations: list[float],
    crossfade_seconds: float,
) -> tuple[list[ChapterEntry], float]:
    """Compute YouTube chapter start timestamps and total mixed duration."""
    if len(track_titles) != len(track_durations) or not track_titles:
        raise ValueError("track_titles and track_durations must be non-empty and equal length")
    chapters: list[ChapterEntry] = []
    cursor = 0.0
    for idx, (title, dur) in enumerate(zip(track_titles, track_durations)):
        chapters.append(ChapterEntry(start_seconds=cursor, title=title))
        if idx < len(track_durations) - 1:
            effective_xfade = _clamp_crossfade(crossfade_seconds, dur, track_durations[idx + 1])
            cursor += max(0.0, dur - effective_xfade)
        else:
            cursor += dur
    return chapters, cursor


def _clamp_crossfade(crossfade: float, dur_a: float, dur_b: float) -> float:
    if crossfade <= 0:
        return 0.0
    return min(crossfade, dur_a * 0.4, dur_b * 0.4)


def build_audio_mix(
    tracks: list[tuple[AudioTrackSpec, Path]],
    output_audio: Path,
    crossfade_seconds: float,
    defaults: RenderDefaults,
    target_duration: float | None = None,
) -> tuple[list[ChapterEntry], float]:
    """Crossfade multiple audio tracks into a single normalized AAC file and return chapters."""
    durations = [probe_media(path).duration for _, path in tracks]
    titles = [spec.title for spec, _ in tracks]
    chapters, mixed_duration = compute_chapters(titles, durations, crossfade_seconds)

    cmd = ["ffmpeg", "-y"]
    for _, path in tracks:
        cmd.extend(["-i", str(path)])

    if len(tracks) == 1:
        filter_parts = [
            f"[0:a]aresample={defaults.audio_sample_rate},aformat=channel_layouts=stereo[aout]"
        ]
    else:
        filter_parts = [
            f"[{i}:a]aresample={defaults.audio_sample_rate},aformat=channel_layouts=stereo[a{i}]"
            for i in range(len(tracks))
        ]
        prev = "a0"
        for i in range(1, len(tracks)):
            xfade = _clamp_crossfade(crossfade_seconds, durations[i - 1], durations[i])
            out_label = "aout" if i == len(tracks) - 1 else f"m{i}"
            if xfade > 0.05:
                filter_parts.append(
                    f"[{prev}][a{i}]acrossfade=d={xfade:.3f}:c1=tri:c2=tri[{out_label}]"
                )
            else:
                filter_parts.append(f"[{prev}][a{i}]concat=n=2:v=0:a=1[{out_label}]")
            prev = out_label

    if target_duration is not None and target_duration > mixed_duration + 0.5:
        # Loop the mixed audio smoothly to cover the requested duration (e.g., Pomodoro)
        loop_count = math.ceil(target_duration / max(mixed_duration, 0.1))
        filter_parts.append(
            f"[aout]aloop=loop={loop_count}:size=2e+09,atrim=0:{target_duration:.3f},"
            f"afade=t=out:st={max(0.0, target_duration - 2.0):.3f}:d=2[afinal]"
        )
        final_map = "[afinal]"
        final_duration = target_duration
    elif target_duration is not None and target_duration < mixed_duration:
        filter_parts.append(
            f"[aout]atrim=0:{target_duration:.3f},"
            f"afade=t=out:st={max(0.0, target_duration - 2.0):.3f}:d=2[afinal]"
        )
        final_map = "[afinal]"
        final_duration = target_duration
    else:
        final_map = "[aout]"
        final_duration = mixed_duration

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            final_map,
            "-c:a",
            defaults.audio_codec,
            "-b:a",
            defaults.audio_bitrate,
            "-ar",
            str(defaults.audio_sample_rate),
            str(output_audio),
        ]
    )
    run_ffmpeg(cmd)
    return chapters, final_duration


def normalize_video_clip(
    src: Path,
    dst: Path,
    width: int,
    height: int,
    fps: int,
    defaults: RenderDefaults,
) -> MediaInfo:
    """Normalize a short video clip to uniform H.264/fps/resolution for stream-copy looping."""
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},format={defaults.pixel_format}"
    )
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-an",
            "-vf",
            vf,
            "-c:v",
            defaults.video_codec,
            "-preset",
            defaults.ffmpeg_preset,
            "-pix_fmt",
            defaults.pixel_format,
            "-video_track_timescale",
            "30000",
            "-movflags",
            "+faststart",
            str(dst),
        ]
    )
    return probe_media(dst)


def assemble_stream_copy_video(
    intro_norm: Path | None,
    loop_norm: Path,
    audio_mix: Path,
    output_mp4: Path,
    target_duration: float,
    concat_list_path: Path,
) -> Path:
    """Concatenate intro + repeated loop via zero-reencode stream copy (-c:v copy)."""
    intro_dur = probe_media(intro_norm).duration if intro_norm is not None else 0.0
    loop_dur = probe_media(loop_norm).duration
    if loop_dur <= 0:
        raise ValueError(f"Loop video has non-positive duration: {loop_norm}")

    remaining = max(0.0, target_duration - intro_dur)
    loop_repeats = max(1, math.ceil(remaining / loop_dur))

    lines: list[str] = []
    if intro_norm is not None:
        lines.append(f"file '{intro_norm.resolve().as_posix()}'")
    loop_line = f"file '{loop_norm.resolve().as_posix()}'"
    lines.extend([loop_line] * loop_repeats)
    concat_list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list_path),
            "-i",
            str(audio_mix),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-t",
            f"{target_duration:.3f}",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    return output_mp4


def escape_drawtext(text: str) -> str:
    """Escape special characters for ffmpeg drawtext filter."""
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def has_ffmpeg_filter(filter_name: str) -> bool:
    """Check whether the installed ffmpeg binary supports a given filter."""
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-filters"],
        check=False,
        capture_output=True,
        text=True,
    )
    return filter_name in res.stdout


def extract_last_frame(video_path: Path, output_image: Path) -> Path:
    """Extract the final frame of a video clip for seamless intro-to-loop continuity (ADR 0001)."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    output_image.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-sseof",
            "-0.1",
            "-i",
            str(video_path),
            "-update",
            "1",
            "-frames:v",
            "1",
            str(output_image),
        ]
    )
    return output_image
