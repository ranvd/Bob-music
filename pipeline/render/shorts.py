"""9:16 vertical Shorts / Instagram Reels / X teaser renderer."""

from __future__ import annotations

import math

from pipeline.render.base import BaseVideoRenderer, RenderContext, RenderResult, register_renderer
from pipeline.render.ffmpeg_utils import (
    escape_drawtext,
    has_ffmpeg_filter,
    probe_media,
    run_ffmpeg,
)


@register_renderer("shorts")
class ShortsRenderer(BaseVideoRenderer):
    """Generates a 9:16 vertical highlight clip with optional hook text overlay."""

    def render(self, ctx: RenderContext) -> RenderResult:
        shorts = ctx.job.shorts
        max_dur = ctx.profile.max_duration_seconds or 45
        duration = min(float(shorts.duration_seconds), float(max_dur))

        track_idx = min(shorts.source_track_index, len(ctx.job.audio_tracks) - 1)
        track_path = ctx.resolve_asset(ctx.job.audio_tracks[track_idx].file)
        track_dur = probe_media(track_path).duration
        start_sec = max(0.0, min(shorts.start_seconds, max(0.0, track_dur - 1.0)))
        actual_duration = min(duration, max(1.0, track_dur - start_sec))

        visual_src = ctx.resolve_asset(ctx.job.loop_video)
        visual_dur = max(0.1, probe_media(visual_src).duration)
        loop_count = max(0, math.ceil(actual_duration / visual_dur) - 1)

        vf_parts = [
            f"scale={ctx.profile.width}:{ctx.profile.height}:force_original_aspect_ratio=increase",
            f"crop={ctx.profile.width}:{ctx.profile.height}",
            f"fps={ctx.profile.fps}",
            f"format={ctx.defaults.pixel_format}",
        ]
        if shorts.hook_text.strip() and has_ffmpeg_filter("drawtext"):
            escaped = escape_drawtext(shorts.hook_text.strip())
            vf_parts.append(
                f"drawtext=text='{escaped}':x=(w-tw)/2:y=h*0.16:"
                f"fontsize=46:fontcolor=white@0.95:"
                f"box=1:boxcolor=black@0.45:boxborderw=18"
            )

        fade_dur = min(1.0, actual_duration * 0.25)
        af = (
            f"atrim={start_sec:.3f}:{start_sec + actual_duration:.3f},"
            f"asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade_dur:.3f},"
            f"afade=t=out:st={max(0.0, actual_duration - fade_dur):.3f}:d={fade_dur:.3f}"
        )

        output_mp4 = ctx.output_dir / f"{ctx.job.job_id}_short.mp4"
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-stream_loop",
                str(loop_count),
                "-i",
                str(visual_src),
                "-i",
                str(track_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-vf",
                ",".join(vf_parts),
                "-af",
                af,
                "-c:v",
                ctx.defaults.video_codec,
                "-preset",
                ctx.defaults.ffmpeg_preset,
                "-pix_fmt",
                ctx.defaults.pixel_format,
                "-c:a",
                ctx.defaults.audio_codec,
                "-b:a",
                ctx.defaults.audio_bitrate,
                "-ar",
                str(ctx.defaults.audio_sample_rate),
                "-t",
                f"{actual_duration:.3f}",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        )

        return RenderResult(
            primary_video=output_mp4,
            duration_seconds=actual_duration,
            shorts_video=output_mp4,
        )
