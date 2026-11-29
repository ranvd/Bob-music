# 0001: Browser Profile Isolation and End-to-End Automation Handoff

- Status: Accepted
- Date: 2026-11-29

To run browser-based media generation (Google Ultra AI plan) and cross-platform publishing (YouTube, X, Instagram) reliably on a Raspberry Pi 5 (8GB) without Google multi-account confusion or excessive disk/RAM overhead, we partition persistent Chrome/Chromium profiles into exactly two classes: dedicated **Google Ultra generation profiles** (`browser_profiles/ultra_1`..`ultra_5`) and a single **unified AmeIro channel profile** (`browser_profiles/ameiro_channel`) shared across YouTube, X, and Instagram. We rejected separate per-platform social profiles (`youtube`, `social_x`, `social_ig`) because all channel social accounts belong to the same brand (`ameiro.sounds@gmail.com`) and benefit from multi-tab publishing in one session. Going forward, all manual login launches and Playwright automation MUST share `--password-store=basic` via `pipeline/browser/chrome.py` so session cookies remain portable across Linux Desktop and headless/SSH Raspberry Pi 5 environments.

## Context

During the first live end-to-end production test (`jobs/2026-11-29_tokyo-midnight-rain-jazz/job.yaml`, published at `https://youtu.be/3lVk0UsvcIk` and `@AmeIroMusic`), we validated the full **Flow Music + Google Flow -> ffmpeg Render -> YouTube Studio + X** journey using Playwright with persistent Chrome profiles. That live run surfaced concrete platform constraints:

1. **Linux Cookie-Store Mismatch:** Logging in via standard Chrome (GNOME Keyring `v11`) and subsequently opening the same `--user-data-dir` via Playwright (which defaults to `--password-store=basic` `v10`) caused Chromium to fail cookie decryption and wipe saved login sessions.
2. **Unnecessary Social Profile Fragmentation:** Maintaining separate Chromium profiles for YouTube, X, and Instagram duplicates ~100MB+ of browser cache per profile on Raspberry Pi 5 without solving any account-collision problem, whereas separating the personal Google Ultra AI account (`ultra_1`) from the AmeIro brand Google account (`ameiro_channel`) is strictly necessary to prevent `/u/0` vs `/u/1` account mix-ups.
3. **Live Web UI Quirks Observed (Currently in Ad-Hoc Scripts):**
   - **Flow Music (`https://www.flowmusic.app/`):** The Compose panel (`Instrumental` ON) reliably generates full instrumental tracks; downloading via Radix UI submenu (`... -> Download -> WAV`) requires JS `.click()` on `[role="menuitem"]:has-text("WAV")` inside `expect_download` because `<html class="mono">` intercepts standard Playwright pointer events.
   - **Google Flow (`https://flow.google.com/`):** `Nano Banana 2.1` (16:9 Image) produced cohesive hand-drawn anime keyframes, and `Omni 1.2 Flash` (720p, 8s, 16:9, x1 Video) generated `intro.mp4` and `loop.mp4`. Because `loop.mp4` was generated without attaching the keyframe (or the last frame of `intro.mp4`), its camera framing shifted relative to `intro.mp4`.
   - **YouTube Studio (`https://studio.youtube.com/`):** Clicking `Publish` before `"Uploading "` reaches 100% and closing the browser aborts the upload mid-stream. The automation must wait for upload completion before closing the context.
   - **X (`https://x.com/`):** Navigating to `x.com/intent/tweet?text=...` and targeting `input[type="file"]` attached the 9:16 Short video to the background Home composer while the modal posted text + YouTube URL only.

## Decision

1. **Two-Class Persistent Profile Layout (`browser_profiles/`, git-ignored):**
   - `browser_profiles/ultra_1` (and optional `ultra_2`..`ultra_5`): Reserved exclusively for Google Ultra AI accounts (`flow.google.com`, `www.flowmusic.app`, Google Colab).
   - `browser_profiles/ameiro_channel`: Single shared profile for all **AmeIro** channel publishing & engagement (`studio.youtube.com`, `x.com`, and future `instagram.com`).
   - Update `config/accounts.example.yaml`, `pipeline/accounts.py`, and `pipeline/cli.py` so `youtube`, `x_twitter`, and `instagram` default to `browser_profiles/ameiro_channel`.
2. **Unified Cookie Store Invariant:**
   - All browser launches (`build_chrome_command` and `playwright_persistent_kwargs` in `pipeline/browser/chrome.py`) MUST pass `--password-store=basic` and omit `--enable-automation`.
3. **Handoff Improvement Backlog (Next Implementation Tasks):**
   - **Formalize Flow & Flow Music Automation (`pipeline/browser/flow.py`):** Move verified Playwright Compose/WAV download and Flow Image+Video generation steps into reusable, testable functions.
   - **Seamless Intro-to-Loop Visual Continuity:** Extract the final frame of `intro.mp4` via `ffmpeg` (or attach the approved keyframe image to both `intro.mp4` and `loop.mp4`) before generating `loop.mp4` in Flow so the transition has zero framing jump.
   - **Formalize YouTube Studio & X Playwright Publishers (`pipeline/publish/`):**
     - YouTube Studio: Enforce waiting until `"Uploading "` clears (100%) before closing context; support optional custom thumbnail upload (once channel phone verification is enabled) and playlist assignment.
     - X: Compose directly on `https://x.com/home` or `https://x.com/compose/post` (avoiding `intent/tweet` modal mismatch) so the 9:16 Short video, English hook copy, YouTube URL, and hashtags publish together in one post.
   - **Long-Form Multi-Track Mixes:** Generate 4–8 cohesive tracks per release in Flow Music so `LongFormRenderer` produces 15–60 minute mixes with full YouTube chapter tracklists.

## Alternatives Considered

- **Separate Profile per Social Platform (`youtube`, `social_x`, `social_ig`):** Rejected because all three belong to the same AmeIro brand identity; splitting them triples disk footprint on Raspberry Pi 5 and adds extra login/maintenance steps with no isolation benefit.
- **Single Global Profile for Everything (Ultra + AmeIro):** Rejected because mixing personal Google Ultra accounts with the brand YouTube Google account (`ameiro.sounds@gmail.com`) causes frequent Google `/u/0` vs `/u/1` session collisions and risks uploading to the wrong channel.
- **GNOME Keyring Default Cookie Store:** Rejected because Playwright's default `--password-store=basic` breaks `v11` keyring cookies on Linux Desktop and fails in headless/SSH Raspberry Pi 5 environments without an unlocked desktop keyring.

## Consequences

- **Enforced invariant:** `tests/test_browser_and_publish.py` verifies `--password-store=basic` in `build_chrome_command`; future PRs modifying `pipeline/accounts.py` or `pipeline/cli.py` should assert `ameiro_channel` as the unified default social profile.
- **Trade-off:** Using `--password-store=basic` stores local Chromium cookies without desktop keyring encryption, so `browser_profiles/` and `config/accounts.yaml` MUST remain git-ignored and protected with strict OS permissions (`chmod 600` / user-only directory access) on both dev machines and Raspberry Pi 5.
