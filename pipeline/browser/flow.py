"""Google Ultra AI (Flow & Flow Music) browser session, Playwright automation & download intake."""

from __future__ import annotations

import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from pipeline.browser.chrome import (
    ChromeLaunchOptions,
    launch_chrome,
    playwright_persistent_kwargs,
)
from pipeline.config import JobManifest
from pipeline.render.ffmpeg_utils import extract_last_frame

FLOW_VIDEO_URL = "https://flow.google.com/"
FLOW_MUSIC_URL = "https://www.flowmusic.app/"

VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
AUDIO_EXTENSIONS = {".wav", ".flac", ".mp3", ".m4a", ".aac"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

DEFAULT_MUSIC_PROMPT = (
    "warm late-night Japanese cozy jazz, mellow Rhodes electric piano, soft brushed drums, "
    "gentle upright bass, subtle warm vinyl crackle and soft rain ambience, "
    "nostalgic relaxing midnight Tokyo cafe mood, 76 BPM"
)
DEFAULT_IMAGE_PROMPT = (
    "hand-drawn 2D anime background illustration, cozy midnight Tokyo rain-soaked jazz cafe interior, "
    "warm amber tungsten pendant lamps glowing over wooden counter, steaming cup of pour-over coffee and "
    "vintage vinyl turntable beside large glass window with rain streaks and blurred neon Tokyo street lights outside, "
    "soft painterly shading, Studio Ghibli and Makoto Shinkai nostalgic atmosphere, subtle film grain, 16:9 widescreen, no text"
)
DEFAULT_INTRO_PROMPT = (
    "cool cinematic opening shot, slow smooth camera push-in from the rain-streaked glass window "
    "into the cozy hand-drawn 2D anime Tokyo midnight jazz cafe, warm amber pendant lights glowing, "
    "steaming pour-over coffee and gently spinning vinyl record on the wooden counter, "
    "soft neon Tokyo street reflections in the rain outside, relaxing nostalgic anime atmosphere"
)
DEFAULT_LOOP_PROMPT = (
    "static locked tripod camera, zero camera movement, hand-drawn 2D anime Tokyo midnight jazz cafe, "
    "continuous gentle rain streaks falling outside the large window, soft steam rising steadily from "
    "the hot coffee cup, vinyl record spinning smoothly, warm amber lamp light, calm seamless ambient loop"
)


@dataclass(frozen=True)
class IntakeSummary:
    copied_files: list[Path]
    missing_assets: list[str]


@dataclass(frozen=True)
class GeneratedAssets:
    audio_files: list[Path]
    thumbnail: Path | None
    intro_video: Path | None
    loop_video: Path | None


def open_flow_session(
    profile_dir: Path,
    include_music: bool = True,
    remote_debugging_port: int | None = 9222,
) -> list[str]:
    """Open Flow (and optionally Flow Music) in a persistent Chrome/Chromium profile."""
    urls = [FLOW_VIDEO_URL]
    if include_music:
        urls.append(FLOW_MUSIC_URL)
    launch_chrome(
        ChromeLaunchOptions(
            profile_dir=profile_dir,
            urls=urls,
            remote_debugging_port=remote_debugging_port,
        )
    )
    return urls


def extract_or_move_download(downloaded_path: Path, target_path: Path, allowed_exts: set[str]) -> Path:
    """Save a downloaded file (unzipping Flow archives when needed) into target_path."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if downloaded_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(downloaded_path) as zf:
            matches = [
                n for n in zf.namelist() if Path(n).suffix.lower() in allowed_exts
            ]
            if not matches:
                raise RuntimeError(f"No matching media in {downloaded_path}: {zf.namelist()}")
            target_path.write_bytes(zf.read(matches[0]))
        downloaded_path.unlink()
    else:
        downloaded_path.replace(target_path)
    return target_path


def resolve_generation_prompts(job: JobManifest) -> dict[str, str]:
    """Resolve Flow / Flow Music prompts from job.metadata['prompts'] with cozy anime defaults."""
    custom = job.metadata.get("prompts", {}) or {}
    return {
        "music": str(custom.get("music") or DEFAULT_MUSIC_PROMPT),
        "image": str(custom.get("image") or DEFAULT_IMAGE_PROMPT),
        "intro": str(custom.get("intro") or DEFAULT_INTRO_PROMPT),
        "loop": str(custom.get("loop") or DEFAULT_LOOP_PROMPT),
    }


def generate_job_assets(
    job: JobManifest,
    profile_dir: Path,
    raw_dir: Path,
    headless: bool = False,
    audio_format: str = "WAV",
) -> GeneratedAssets:
    """Automate Flow Music (audio) and Google Flow (keyframe, intro, loop) via Playwright."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for automated Flow generation. Install with: pip install playwright"
        ) from exc

    raw_dir.mkdir(parents=True, exist_ok=True)
    prompts = resolve_generation_prompts(job)
    audio_files: list[Path] = []
    thumb_path: Path | None = None
    intro_path: Path | None = None
    loop_path: Path | None = None

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            **playwright_persistent_kwargs(profile_dir, headless=headless),
            viewport={"width": 1366, "height": 860},
            accept_downloads=True,
        )
        try:
            # 1. Flow Music: generate all configured instrumental tracks (resumable if file exists)
            p_music = ctx.pages[0] if ctx.pages else ctx.new_page()
            for track_idx, track_spec in enumerate(job.audio_tracks):
                audio_dest = raw_dir / Path(track_spec.file).name
                if audio_dest.exists():
                    audio_files.append(audio_dest)
                    continue
                p_music.goto(FLOW_MUSIC_URL, wait_until="domcontentloaded", timeout=30000)
                p_music.wait_for_timeout(3000)

                compose_btn = p_music.locator('button[aria-label="Open compose panel"]').first
                if compose_btn.count() > 0:
                    compose_btn.click()
                    p_music.wait_for_timeout(1500)
                inst_btn = p_music.locator('button[aria-label="Toggle instrumental mode"]').first
                if inst_btn.count() > 0:
                    inst_btn.click()
                    p_music.wait_for_timeout(400)

                track_prompt = prompts["music"]
                if len(job.audio_tracks) > 1:
                    track_prompt = f"{track_prompt}, variation {track_idx + 1}: {track_spec.title}"

                textareas = p_music.locator("textarea:visible")
                if textareas.count() > 0:
                    textareas.last.click()
                    textareas.last.fill(track_prompt)
                    p_music.wait_for_timeout(400)
                    p_music.get_by_role("button", name="Generate", exact=True).first.click()

                # Wait up to 90s for the song card's "..." options button to appear
                more_btn = p_music.locator('button[aria-label*="More" i], button[aria-label*="option" i]').first
                more_btn.wait_for(state="visible", timeout=90000)
                p_music.wait_for_timeout(2000)
                more_btn.click()
                p_music.wait_for_timeout(600)
                p_music.locator('[role="menuitem"]:has-text("Download")').first.hover()
                p_music.wait_for_timeout(600)
                fmt_item = p_music.locator(f'[role="menuitem"]:has-text("{audio_format}")').first
                fmt_item.wait_for(state="visible", timeout=5000)
                with p_music.expect_download(timeout=60000) as dl_info:
                    # Use JS click to bypass Radix UI portal pointer-event interception
                    fmt_item.evaluate("el => el.click()")
                dl_info.value.save_as(str(audio_dest))
                audio_files.append(audio_dest)

            # 2. Google Flow: create project -> 16:9 anime keyframe -> intro + loop videos
            p_flow = ctx.new_page()
            p_flow.goto(FLOW_VIDEO_URL, wait_until="domcontentloaded", timeout=30000)
            p_flow.wait_for_timeout(4000)
            p_flow.get_by_text("New project", exact=False).first.click()
            p_flow.wait_for_timeout(5000)

            textbox = p_flow.locator('[role="textbox"][aria-label*="What do you want to create" i]').first
            textbox.click()
            textbox.fill(prompts["image"])
            p_flow.wait_for_timeout(400)
            p_flow.locator('button[aria-label="Start generation"]').first.click()

            # Wait for keyframe download button to appear
            dl_btns = p_flow.locator('button:has-text("download"), button[aria-label*="Download" i]')
            dl_btns.first.wait_for(state="visible", timeout=90000)
            p_flow.wait_for_timeout(2000)
            with p_flow.expect_download(timeout=30000) as dl_info:
                dl_btns.first.click()
            tmp_thumb = raw_dir / f"_dl_{dl_info.value.suggested_filename}"
            dl_info.value.save_as(str(tmp_thumb))
            thumb_name = Path(job.thumbnail).name if job.thumbnail else "thumbnail.png"
            thumb_path = extract_or_move_download(tmp_thumb, raw_dir / thumb_name, IMAGE_EXTENSIONS)

            # Switch to Video mode (16:9, x1)
            p_flow.locator('button[aria-label="Settings trigger"]').first.click()
            p_flow.wait_for_timeout(800)
            p_flow.get_by_text("Video", exact=True).first.click()
            p_flow.wait_for_timeout(800)
            x1_btn = p_flow.get_by_text("x1", exact=True).first
            if x1_btn.count() > 0 and x1_btn.is_visible():
                x1_btn.click()
                p_flow.wait_for_timeout(400)
            p_flow.keyboard.press("Escape")
            p_flow.wait_for_timeout(500)

            def _submit_video(prompt_text: str, attach_keyframe: bool) -> None:
                if attach_keyframe:
                    add_ing = p_flow.locator('button[aria-label="Add ingredients to the prompt box"]').first
                    if add_ing.count() > 0:
                        add_ing.click()
                        p_flow.wait_for_timeout(1200)
                        picker_imgs = p_flow.locator('[role="dialog"] img, [role="menu"] img, [role="listbox"] img')
                        if picker_imgs.count() > 0:
                            picker_imgs.first.click()
                            p_flow.wait_for_timeout(800)
                        p_flow.keyboard.press("Escape")
                        p_flow.wait_for_timeout(400)
                textbox.click()
                textbox.fill(prompt_text)
                p_flow.wait_for_timeout(400)
                p_flow.locator('button[aria-label="Start generation"]').first.click()
                p_flow.wait_for_timeout(3000)

            expected_dl_count = 1
            if job.intro_video:
                _submit_video(prompts["intro"], attach_keyframe=True)
                expected_dl_count += 1
            # Attach the same approved keyframe to loop.mp4 for seamless visual continuity (ADR 0001)
            _submit_video(prompts["loop"], attach_keyframe=True)
            expected_dl_count += 1

            # Wait up to 180s for all Flow video cards to finish generating
            for _ in range(18):
                if dl_btns.count() >= expected_dl_count:
                    break
                p_flow.wait_for_timeout(10000)

            # Top row (index 0) is newest = loop, next row (index 1) = intro
            with p_flow.expect_download(timeout=45000) as dl_info:
                dl_btns.nth(0).click()
            tmp_loop = raw_dir / f"_dl_{dl_info.value.suggested_filename}"
            dl_info.value.save_as(str(tmp_loop))
            loop_path = extract_or_move_download(
                tmp_loop, raw_dir / Path(job.loop_video).name, VIDEO_EXTENSIONS
            )

            if job.intro_video and dl_btns.count() >= 2:
                p_flow.wait_for_timeout(1200)
                with p_flow.expect_download(timeout=45000) as dl_info:
                    dl_btns.nth(1).click()
                tmp_intro = raw_dir / f"_dl_{dl_info.value.suggested_filename}"
                dl_info.value.save_as(str(tmp_intro))
                intro_path = extract_or_move_download(
                    tmp_intro, raw_dir / Path(job.intro_video).name, VIDEO_EXTENSIONS
                )
                # Save final intro frame for optional frame-anchored loop regeneration
                extract_last_frame(intro_path, raw_dir / "intro_last_frame.png")
        finally:
            ctx.close()

    return GeneratedAssets(
        audio_files=audio_files,
        thumbnail=thumb_path,
        intro_video=intro_path,
        loop_video=loop_path,
    )


def ingest_downloads(
    downloads_dir: Path,
    job: JobManifest,
    raw_dir: Path,
) -> IntakeSummary:
    """Copy matching media files from a browser downloads folder into a job's raw/ directory.

    Matches files either by exact target filename from job.yaml (e.g. `loop.mp4`, `track_01.wav`)
    or maps newest downloaded video/audio/image files when exact names are absent.
    """
    if not downloads_dir.exists():
        raise FileNotFoundError(f"Downloads directory does not exist: {downloads_dir}")
    raw_dir.mkdir(parents=True, exist_ok=True)

    candidates = sorted(
        (p for p in downloads_dir.iterdir() if p.is_file() and not p.name.endswith(".crdownload")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    by_name = {p.name: p for p in candidates}
    used: set[Path] = set()
    copied: list[Path] = []
    missing: list[str] = []

    def _assign(target_rel: str, allowed_exts: set[str]) -> None:
        target_name = Path(target_rel).name
        dest = raw_dir / target_name
        if dest.exists():
            return
        if target_name in by_name and by_name[target_name] not in used:
            src = by_name[target_name]
            shutil.copy2(src, dest)
            used.add(src)
            copied.append(dest)
            return
        for cand in candidates:
            if cand not in used and cand.suffix.lower() in allowed_exts:
                shutil.copy2(cand, dest)
                used.add(cand)
                copied.append(dest)
                return
        missing.append(target_name)

    if job.intro_video:
        _assign(job.intro_video, VIDEO_EXTENSIONS)
    _assign(job.loop_video, VIDEO_EXTENSIONS)
    if job.thumbnail:
        _assign(job.thumbnail, IMAGE_EXTENSIONS)
    for track in job.audio_tracks:
        _assign(track.file, AUDIO_EXTENSIONS)

    return IntakeSummary(copied_files=copied, missing_assets=missing)
