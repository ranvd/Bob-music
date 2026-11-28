"""Typed configuration and job manifest loaders."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"YAML file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping at root of {path}")
    return data


def resolve_config_path(config_dir: Path, name: str) -> Path:
    """Resolve `<name>.yaml`, falling back to `<name>.example.yaml`."""
    primary = config_dir / f"{name}.yaml"
    if primary.exists():
        return primary
    example = config_dir / f"{name}.example.yaml"
    if example.exists():
        return example
    raise FileNotFoundError(f"Neither {primary} nor {example} exists")


@dataclass(frozen=True)
class StorageConfig:
    scratch_dir: Path
    mount_point: Path
    cleanup_local_after_archive: bool
    rclone_remote: str
    gdrive_root: str
    library_music: str
    library_visuals: str
    library_sfx: str
    inbox: str
    archive: str
    transfers: int = 4

    @classmethod
    def from_yaml(cls, path: Path, repo_root: Path | None = None) -> StorageConfig:
        raw = _load_yaml(path)
        local = raw.get("local", {})
        rclone = raw.get("rclone", {})
        paths = rclone.get("paths", {})
        base = repo_root or Path.cwd()
        scratch = Path(local.get("scratch_dir", "workspace_media"))
        if not scratch.is_absolute():
            scratch = base / scratch
        return cls(
            scratch_dir=scratch,
            mount_point=Path(local.get("mount_point", "/mnt/bob_gdrive")),
            cleanup_local_after_archive=bool(local.get("cleanup_local_after_archive", True)),
            rclone_remote=str(rclone.get("remote_name", "gdrive")),
            gdrive_root=str(rclone.get("gdrive_root", "Bob_Media")),
            library_music=str(paths.get("library_music", "Bob_Media/library/music")),
            library_visuals=str(paths.get("library_visuals", "Bob_Media/library/visuals")),
            library_sfx=str(paths.get("library_sfx", "Bob_Media/library/sfx")),
            inbox=str(paths.get("inbox", "Bob_Media/inbox")),
            archive=str(paths.get("archive", "Bob_Media/archive")),
            transfers=int(rclone.get("transfers", 4)),
        )


@dataclass(frozen=True)
class RenderDefaults:
    video_codec: str = "libx264"
    pixel_format: str = "yuv420p"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    audio_sample_rate: int = 48000
    ffmpeg_preset: str = "veryfast"


@dataclass(frozen=True)
class PomodoroPreset:
    focus_minutes: float
    break_minutes: float
    cycles: int


@dataclass(frozen=True)
class VideoProfile:
    name: str
    renderer: str
    width: int
    height: int
    fps: int
    crossfade_seconds: float = 0.0
    max_duration_seconds: int | None = None
    presets: dict[str, PomodoroPreset] = field(default_factory=dict)


@dataclass(frozen=True)
class VideoProfilesConfig:
    defaults: RenderDefaults
    profiles: dict[str, VideoProfile]

    @classmethod
    def from_yaml(cls, path: Path) -> VideoProfilesConfig:
        raw = _load_yaml(path)
        d = raw.get("defaults", {})
        defaults = RenderDefaults(
            video_codec=str(d.get("video_codec", "libx264")),
            pixel_format=str(d.get("pixel_format", "yuv420p")),
            audio_codec=str(d.get("audio_codec", "aac")),
            audio_bitrate=str(d.get("audio_bitrate", "192k")),
            audio_sample_rate=int(d.get("audio_sample_rate", 48000)),
            ffmpeg_preset=str(d.get("ffmpeg_preset", "veryfast")),
        )
        profiles: dict[str, VideoProfile] = {}
        for name, cfg in raw.get("profiles", {}).items():
            presets: dict[str, PomodoroPreset] = {}
            for preset_name, p_cfg in cfg.get("presets", {}).items():
                presets[preset_name] = PomodoroPreset(
                    focus_minutes=float(p_cfg["focus_minutes"]),
                    break_minutes=float(p_cfg["break_minutes"]),
                    cycles=int(p_cfg["cycles"]),
                )
            profiles[name] = VideoProfile(
                name=name,
                renderer=str(cfg["renderer"]),
                width=int(cfg["width"]),
                height=int(cfg["height"]),
                fps=int(cfg["fps"]),
                crossfade_seconds=float(cfg.get("crossfade_seconds", 0.0)),
                max_duration_seconds=(
                    int(cfg["max_duration_seconds"])
                    if cfg.get("max_duration_seconds") is not None
                    else None
                ),
                presets=presets,
            )
        return cls(defaults=defaults, profiles=profiles)

    def get_profile(self, name: str) -> VideoProfile:
        if name not in self.profiles:
            available = ", ".join(sorted(self.profiles))
            raise KeyError(f"Unknown video profile '{name}'. Available: {available}")
        return self.profiles[name]


@dataclass(frozen=True)
class AudioTrackSpec:
    file: str
    title: str


@dataclass(frozen=True)
class PomodoroJobSpec:
    enabled: bool = False
    preset: str = "classic_25_5"
    focus_minutes: float | None = None
    break_minutes: float | None = None
    cycles: int | None = None
    chime_file: str | None = None


@dataclass(frozen=True)
class ShortsJobSpec:
    enabled: bool = True
    source_track_index: int = 0
    start_seconds: float = 0.0
    duration_seconds: float = 35.0
    hook_text: str = ""


@dataclass(frozen=True)
class JobManifest:
    job_id: str
    product_line: str
    status: str
    intro_video: str | None
    loop_video: str
    thumbnail: str | None
    audio_tracks: list[AudioTrackSpec]
    pomodoro: PomodoroJobSpec
    shorts: ShortsJobSpec
    metadata: dict[str, Any]
    source_path: Path

    @classmethod
    def from_yaml(cls, path: Path) -> JobManifest:
        raw = _load_yaml(path)
        job_id = str(raw.get("job_id", "")).strip()
        if not job_id:
            raise ValueError(f"job_id is required in {path}")
        assets = raw.get("assets", {})
        loop_video = str(assets.get("loop_video", "")).strip()
        if not loop_video:
            raise ValueError(f"assets.loop_video is required in {path}")

        tracks: list[AudioTrackSpec] = []
        for idx, item in enumerate(assets.get("audio_tracks", [])):
            if not isinstance(item, dict) or not item.get("file"):
                raise ValueError(f"assets.audio_tracks[{idx}].file is required in {path}")
            tracks.append(
                AudioTrackSpec(
                    file=str(item["file"]),
                    title=str(item.get("title") or f"Track {idx + 1}"),
                )
            )
        if not tracks:
            raise ValueError(f"At least one entry in assets.audio_tracks is required in {path}")

        pomo_raw = assets.get("pomodoro", {}) or {}
        pomodoro = PomodoroJobSpec(
            enabled=bool(pomo_raw.get("enabled", False)),
            preset=str(pomo_raw.get("preset", "classic_25_5")),
            focus_minutes=(
                float(pomo_raw["focus_minutes"])
                if pomo_raw.get("focus_minutes") is not None
                else None
            ),
            break_minutes=(
                float(pomo_raw["break_minutes"])
                if pomo_raw.get("break_minutes") is not None
                else None
            ),
            cycles=int(pomo_raw["cycles"]) if pomo_raw.get("cycles") is not None else None,
            chime_file=str(pomo_raw["chime_file"]) if pomo_raw.get("chime_file") else None,
        )

        shorts_raw = raw.get("shorts", {}) or {}
        shorts = ShortsJobSpec(
            enabled=bool(shorts_raw.get("enabled", False)),
            source_track_index=int(shorts_raw.get("source_track_index", 0)),
            start_seconds=float(shorts_raw.get("start_seconds", 0.0)),
            duration_seconds=float(shorts_raw.get("duration_seconds", 35.0)),
            hook_text=str(shorts_raw.get("hook_text", "")),
        )

        intro = assets.get("intro_video")
        thumb = assets.get("thumbnail")
        return cls(
            job_id=job_id,
            product_line=str(raw.get("product_line", "pure_music")),
            status=str(raw.get("status", "draft")),
            intro_video=str(intro) if intro else None,
            loop_video=loop_video,
            thumbnail=str(thumb) if thumb else None,
            audio_tracks=tracks,
            pomodoro=pomodoro,
            shorts=shorts,
            metadata=raw.get("metadata", {}) or {},
            source_path=path,
        )
