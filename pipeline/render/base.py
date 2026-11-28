"""Plugin registry and base interface for extensible video renderers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from pipeline.config import JobManifest, RenderDefaults, VideoProfile


@dataclass(frozen=True)
class RenderContext:
    job: JobManifest
    raw_dir: Path
    tmp_dir: Path
    output_dir: Path
    profile: VideoProfile
    defaults: RenderDefaults

    def resolve_asset(self, relative_or_abs: str) -> Path:
        p = Path(relative_or_abs)
        if p.is_absolute():
            return p
        # Support paths relative to job root (e.g., "raw/loop.mp4") or directly inside raw_dir
        candidate_root = self.raw_dir.parent / p
        if candidate_root.exists():
            return candidate_root
        return self.raw_dir / p


@dataclass(frozen=True)
class RenderResult:
    primary_video: Path
    duration_seconds: float
    chapters: list[str] = field(default_factory=list)
    shorts_video: Path | None = None


class BaseVideoRenderer(ABC):
    """Abstract base class for pluggable video renderers."""

    @abstractmethod
    def render(self, ctx: RenderContext) -> RenderResult:
        """Render the primary video asset for the given job context."""


RENDERER_REGISTRY: dict[str, type[BaseVideoRenderer]] = {}


def register_renderer(name: str):
    """Decorator to register a renderer plugin by name."""

    def _decorator(cls: type[BaseVideoRenderer]) -> type[BaseVideoRenderer]:
        RENDERER_REGISTRY[name] = cls
        return cls

    return _decorator


def get_renderer(name: str) -> BaseVideoRenderer:
    if name not in RENDERER_REGISTRY:
        available = ", ".join(sorted(RENDERER_REGISTRY))
        raise KeyError(f"Unknown renderer '{name}'. Registered: {available}")
    return RENDERER_REGISTRY[name]()
