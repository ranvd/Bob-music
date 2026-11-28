"""Plugin-based ffmpeg rendering engine for Bob."""

from __future__ import annotations

from pathlib import Path

# Import built-in renderer plugins so they self-register into RENDERER_REGISTRY
from pipeline.render import long_form as _long_form  # noqa: F401
from pipeline.render import pomodoro as _pomodoro  # noqa: F401
from pipeline.render import shorts as _shorts  # noqa: F401
from pipeline.config import JobManifest, VideoProfilesConfig
from pipeline.render.base import (
    RENDERER_REGISTRY,
    BaseVideoRenderer,
    RenderContext,
    RenderResult,
    get_renderer,
    register_renderer,
)

__all__ = [
    "BaseVideoRenderer",
    "RENDERER_REGISTRY",
    "RenderContext",
    "RenderResult",
    "get_renderer",
    "register_renderer",
    "render_job",
]


def render_job(
    job: JobManifest,
    profiles_cfg: VideoProfilesConfig,
    raw_dir: Path,
    tmp_dir: Path,
    output_dir: Path,
) -> RenderResult:
    """Render primary video (and optional 9:16 Short) for a job manifest."""
    for d in (raw_dir, tmp_dir, output_dir):
        d.mkdir(parents=True, exist_ok=True)

    profile_key = "pomodoro" if job.pomodoro.enabled else job.product_line
    profile = profiles_cfg.get_profile(profile_key)
    renderer = get_renderer(profile.renderer)

    ctx = RenderContext(
        job=job,
        raw_dir=raw_dir,
        tmp_dir=tmp_dir,
        output_dir=output_dir,
        profile=profile,
        defaults=profiles_cfg.defaults,
    )
    primary_result = renderer.render(ctx)

    shorts_path: Path | None = None
    if job.shorts.enabled and "shorts" in profiles_cfg.profiles:
        shorts_profile = profiles_cfg.get_profile("shorts")
        shorts_renderer = get_renderer(shorts_profile.renderer)
        shorts_ctx = RenderContext(
            job=job,
            raw_dir=raw_dir,
            tmp_dir=tmp_dir,
            output_dir=output_dir,
            profile=shorts_profile,
            defaults=profiles_cfg.defaults,
        )
        shorts_result = shorts_renderer.render(shorts_ctx)
        shorts_path = shorts_result.primary_video

    # Write auto-generated YouTube chapters next to the rendered outputs
    if primary_result.chapters:
        (output_dir / "tracklist.txt").write_text(
            "\n".join(primary_result.chapters) + "\n", encoding="utf-8"
        )

    return RenderResult(
        primary_video=primary_result.primary_video,
        duration_seconds=primary_result.duration_seconds,
        chapters=primary_result.chapters,
        shorts_video=shorts_path,
    )
