"""Long-form video renderer (Pure Music, Anime Remix, Vocal Cover)."""

from __future__ import annotations

from pipeline.render.base import BaseVideoRenderer, RenderContext, RenderResult, register_renderer
from pipeline.render.ffmpeg_utils import (
    assemble_stream_copy_video,
    build_audio_mix,
    normalize_video_clip,
)


@register_renderer("long_form")
class LongFormRenderer(BaseVideoRenderer):
    """Assembles an optional intro + seamless ambient loop + crossfaded audio mix."""

    def render(self, ctx: RenderContext) -> RenderResult:
        tracks = [(spec, ctx.resolve_asset(spec.file)) for spec in ctx.job.audio_tracks]
        audio_mix = ctx.tmp_dir / "audio_mix.m4a"
        chapters, total_duration = build_audio_mix(
            tracks=tracks,
            output_audio=audio_mix,
            crossfade_seconds=ctx.profile.crossfade_seconds,
            defaults=ctx.defaults,
        )

        intro_norm = None
        if ctx.job.intro_video:
            intro_src = ctx.resolve_asset(ctx.job.intro_video)
            intro_norm = ctx.tmp_dir / "intro_norm.mp4"
            normalize_video_clip(
                src=intro_src,
                dst=intro_norm,
                width=ctx.profile.width,
                height=ctx.profile.height,
                fps=ctx.profile.fps,
                defaults=ctx.defaults,
            )

        loop_src = ctx.resolve_asset(ctx.job.loop_video)
        loop_norm = ctx.tmp_dir / "loop_norm.mp4"
        normalize_video_clip(
            src=loop_src,
            dst=loop_norm,
            width=ctx.profile.width,
            height=ctx.profile.height,
            fps=ctx.profile.fps,
            defaults=ctx.defaults,
        )

        output_mp4 = ctx.output_dir / f"{ctx.job.job_id}_long.mp4"
        assemble_stream_copy_video(
            intro_norm=intro_norm,
            loop_norm=loop_norm,
            audio_mix=audio_mix,
            output_mp4=output_mp4,
            target_duration=total_duration,
            concat_list_path=ctx.tmp_dir / "concat.txt",
        )

        return RenderResult(
            primary_video=output_mp4,
            duration_seconds=total_duration,
            chapters=[c.formatted for c in chapters],
        )
