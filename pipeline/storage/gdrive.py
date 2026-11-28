"""rclone-backed Google Drive storage & Raspberry Pi 5 scratch space manager."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from pipeline.config import StorageConfig

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _default_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


class StorageManager:
    """Manages local scratch directories and Google Drive sync/archival via rclone."""

    def __init__(
        self,
        config: StorageConfig,
        runner: CommandRunner | None = None,
    ) -> None:
        self.config = config
        self._run = runner or _default_runner

    def job_dir(self, job_id: str) -> Path:
        if "/" in job_id or "\\" in job_id or ".." in job_id or not job_id.strip():
            raise ValueError(f"Unsafe job_id: {job_id!r}")
        return self.config.scratch_dir / job_id

    def prepare_job_workspace(self, job_id: str) -> dict[str, Path]:
        """Create local scratch subdirectories for an active job."""
        root = self.job_dir(job_id)
        raw_dir = root / "raw"
        tmp_dir = root / "tmp"
        out_dir = root / "output"
        for directory in (raw_dir, tmp_dir, out_dir):
            directory.mkdir(parents=True, exist_ok=True)
        return {"root": root, "raw": raw_dir, "tmp": tmp_dir, "output": out_dir}

    def remote_uri(self, relative_path: str) -> str:
        cleaned = relative_path.lstrip("/")
        return f"{self.config.rclone_remote}:{cleaned}"

    def stage_from_gdrive(self, remote_subpath: str, local_dest: Path) -> Path:
        """Copy an asset or folder from Google Drive into Pi 5 local scratch space."""
        local_dest.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "rclone",
            "copy",
            self.remote_uri(remote_subpath),
            str(local_dest),
            f"--transfers={self.config.transfers}",
        ]
        self._run(cmd)
        return local_dest

    def copy_to_library(self, local_file: Path, library_category: str, subfolder: str = "") -> str:
        """Upload a reusable music, visual, or SFX asset into Google Drive library."""
        if not local_file.exists():
            raise FileNotFoundError(f"Local asset not found: {local_file}")
        category_map = {
            "music": self.config.library_music,
            "visuals": self.config.library_visuals,
            "sfx": self.config.library_sfx,
        }
        if library_category not in category_map:
            raise ValueError(f"Invalid library_category: {library_category!r}")
        dest_rel = category_map[library_category]
        if subfolder:
            dest_rel = f"{dest_rel}/{subfolder.strip('/')}"
        dest_uri = self.remote_uri(dest_rel)
        cmd = [
            "rclone",
            "copy",
            str(local_file),
            dest_uri,
            f"--transfers={self.config.transfers}",
        ]
        self._run(cmd)
        return f"{dest_uri}/{local_file.name}"

    def archive_job(
        self,
        job_id: str,
        manifest_path: Path | None = None,
        cleanup_local: bool | None = None,
    ) -> str:
        """Archive local job outputs & raw assets to Google Drive, then optionally purge local scratch."""
        local_root = self.job_dir(job_id)
        if not local_root.exists():
            raise FileNotFoundError(f"Local job workspace does not exist: {local_root}")

        # Copy manifest snapshot into local job folder before archiving
        if manifest_path is not None and manifest_path.exists():
            shutil.copy2(manifest_path, local_root / "job.yaml")

        # Remove transient intermediate files before uploading to Google Drive
        tmp_dir = local_root / "tmp"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)

        archive_uri = self.remote_uri(f"{self.config.archive}/{job_id}")
        cmd = [
            "rclone",
            "copy",
            str(local_root),
            archive_uri,
            f"--transfers={self.config.transfers}",
        ]
        self._run(cmd)

        should_cleanup = (
            self.config.cleanup_local_after_archive if cleanup_local is None else cleanup_local
        )
        if should_cleanup:
            self.cleanup_local_job(job_id)
        return archive_uri

    def cleanup_local_job(self, job_id: str) -> None:
        """Safely delete a job's local scratch directory inside configured scratch_dir."""
        target = self.job_dir(job_id).resolve()
        scratch_root = self.config.scratch_dir.resolve()
        if scratch_root not in target.parents:
            raise ValueError(f"Refusing to delete path outside scratch_dir: {target}")
        if target.exists():
            shutil.rmtree(target)
