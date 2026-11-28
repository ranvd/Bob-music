"""Pomodoro (Tomato Clock) video renderer with minimalist timer HUD and session chapters."""

from __future__ import annotations

from dataclasses import dataclass

from pipeline.render.base import BaseVideoRenderer, RenderContext, RenderResult, register_renderer
from pipeline.render.ffmpeg_utils import (
    assemble_stream_copy_video,
    build_audio_mix,
    escape_drawtext,
    format_timestamp,
    has_ffmpeg_filter,
    normalize_video_clip,
    run_ffmpeg,
)


@dataclass(frozen=True)
class PomodoroSegment:
    label: str
    start_seconds: float
    duration_seconds: float

    @property
    def end_seconds(self) -> float:
        return self.start_seconds + self.duration_seconds


def build_pomodoro_schedule(
    focus_minutes: float,
    break_minutes: float,
    cycles: int,
) -> tuple[list[PomodoroSegment], float]:
    """Build ordered focus/break segments and total duration in seconds."""
    if focus_minutes <= 0 or cycles <= 0:
        raise ValueError("focus_minutes and cycles must be positive")
    segments: list[PomodoroSegment] = []
    cursor = 0.0
    focus_sec = focus_minutes * 60.0
    break_sec = max(0.0, break_minutes * 60.0)
    for cycle in range(1, cycles + 1):
        segments.append(PomodoroSegment(f"Focus {cycle}/{cycles}", cursor, focus_sec))
        cursor += focus_sec
        if break_sec > 0:
            segments.append(PomodoroSegment(f"Break {cycle}/{cycles}", cursor, break_sec))
            cursor += break_sec
    return segments, cursor


@register_renderer("pomodoro")
class PomodoroRenderer(BaseVideoRenderer):
    """Renders a Pomodoro study/work session with timer HUD overlay when drawtext is available."""

    def render(self, ctx: RenderContext) -> RenderResult:
        pomo = ctx.job.pomodoro
        preset = ctx.profile.presets.get(pomo.preset)
        focus_min = (
            pomo.focus_minutes
            if pomo.focus_minutes is not None
            else (preset.focus_minutes if preset else 25.0)
        )
        break_min = (
            pomo.break_minutes
            if pomo.break_minutes is not None
            else (preset.break_minutes if preset else 5.0)
        )
        cycles = pomo.cycles if pomo.cycles is not None else (preset.cycles if preset else 2)

        segments, total_duration = build_pomodoro_schedule(focus_min, break_min, cycles)

        tracks = [(spec, ctx.resolve_asset(spec.file)) for spec in ctx.job.audio_tracks]
        audio_mix = ctx.tmp_dir / "pomodoro_audio.m4a"
        build_audio_mix(
            tracks=tracks,
            output_audio=audio_mix,
            crossfade_seconds=ctx.profile.crossfade_seconds,
            defaults=ctx.defaults,
            target_duration=total_duration,
        )

        intro_norm = None
        if ctx.job.intro_video:
            intro_norm = ctx.tmp_dir / "intro_norm.mp4"
            normalize_video_clip(
                src=ctx.resolve_asset(ctx.job.intro_video),
                dst=intro_norm,
                width=ctx.profile.width,
                height=ctx.profile.height,
                fps=ctx.profile.fps,
                defaults=ctx.defaults,
            )

        loop_norm = ctx.tmp_dir / "loop_norm.mp4"
        normalize_video_clip(
            src=ctx.resolve_asset(ctx.job.loop_video),
            dst=loop_norm,
            width=ctx.profile.width,
            height=ctx.profile.height,
            fps=ctx.profile.fps,
            defaults=ctx.defaults,
        )

        base_video = ctx.tmp_dir / "pomodoro_base.mp4"
        assemble_stream_copy_video(
            intro_norm=intro_norm,
            loop_norm=loop_norm,
            audio_mix=audio_mix,
            output_mp4=base_video,
            target_duration=total_duration,
            concat_list_path=ctx.tmp_dir / "concat.txt",
        )

        output_mp4 = ctx.output_dir / f"{ctx.job.job_id}_pomodoro.mp4"
        if has_ffmpeg_filter("drawtext"):
            filters: list[str] = []
            for seg in segments:
                label = escape_drawtext(seg.label)
                # Minimalist top-right badge showing session phase and countdown MM:SS
                countdown_expr = (
                    f"%{{eif\\:floor(({seg.end_seconds:.2f}-t)/60)\\:d\\:2}}\\:"
                    f"%{{eif\\:mod(floor(max(0,{seg.end_seconds:.2f}-t)),60)\\:d\\:2}}"
                )
                filters.append(
                    f"drawtext=text='{label}  {countdown_expr}':"
                    f"x=w-tw-48:y=40:fontsize=36:fontcolor=white@0.92:"
                    f"box=1:boxcolor=black@0.42:boxborderw=14:"
                    f"enable='between(t,{seg.start_seconds:.2f},{seg.end_seconds:.2f})'"
                )
            run_ffmpeg(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(base_video),
                    "-vf",
                    ",".join(filters),
                    "-c:v",
                    ctx.defaults.video_codec,
                    "-preset",
                    ctx.defaults.ffmpeg_preset,
                    "-pix_fmt",
                    ctx.defaults.pixel_format,
                    "-c:a",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(output_mp4),
                ]
            )
        else:
            base_video.replace(output_mp4)

        chapters = [f"{format_timestamp(seg.start_seconds)} {seg.label}" for seg in segments]
        return RenderResult(
            primary_video=output_mp4,
            duration_seconds=total_duration,
            chapters=chapters,
        )
