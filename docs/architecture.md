# System Architecture & Storage Layout

## 1. End-to-End Workflow

Every video production run is driven by a single Git-tracked manifest file: `jobs/<job_id>/job.yaml`.

```text
[1. Planning & Metadata (Agent)]
  - Creates jobs/<job_id>/job.yaml (product line, prompts, English SEO, X/IG copy)
        │
        ▼
[2. Media Generation (Browser / Google Ultra AI Plan)]
  - Flow Music -> raw instrumental/cozy tracks
  - Flow (Imagen / Veo) -> keyframe, intro animation, seamless ambient loop
  - Google Colab (optional) -> vocal conversion / audio mastering for Covers
  - Downloaded into local workspace_media/<job_id>/raw/
        │
        ▼
[3. High-Speed Assembly (Raspberry Pi 5 + ffmpeg)]
  - Normalize intro & loop codec parameters -> fast stream-copy long-form video
  - Crossfade audio tracks & auto-compute YouTube chapter timestamps
  - Optional Pomodoro timer overlay & gentle chime audio cues
  - Auto-generate 9:16 vertical highlight clip (Shorts / IG Reels / X video)
        │
        ▼
[4. Cross-Platform Publishing]
  - YouTube (Long-form + Short) via YouTube Data API v3
  - X & Instagram (teaser clip + YouTube funnel link)
        │
        ▼
[5. Cloud Archival & Local Cleanup (rclone -> Google Drive)]
  - Copy reusable music & visuals into gdrive:/Bob_Media/library/
  - Move finished job package to gdrive:/Bob_Media/archive/<job_id>/
  - Purge local workspace_media/<job_id>/ to keep Pi 5 storage free
        │
        ▼
[6. Community Engagement (pipeline/engage — Extensible)]
  - Monitor new viewer comments on YouTube, X, and Instagram
  - Draft warm English replies directly via the agent (zero LLM API cost)
  - Post replies automatically or after optional human approval
```

## 1.1 Modular Extension Boundaries

- **`config/` Separation of Concerns:**
  - `channel.yaml`: Channel branding, playlist IDs, and community engagement rules.
  - `storage.yaml`: `rclone` remote, Google Drive paths, and local scratch cleanup policy.
  - `video_profiles.yaml`: Reusable rendering profiles per video type.
  - `accounts.yaml`: Credentials and Chromium profile paths (git-ignored).
- **Plugin-Based Renderers (`pipeline/render/`):** Each video type registers a renderer under `RENDERER_REGISTRY` (e.g., `long_form`, `pomodoro`, `shorts`). Adding new formats (such as lyric videos, live-radio loops, or compilations) requires only adding a new renderer class and profile entry.

---

## 2. Three-Tier Storage Architecture

Because a Raspberry Pi 5 has limited local storage (microSD or modest SSD), storage is split across three tiers:

| Tier | Location | Contents | Sync / Management |
| :--- | :--- | :--- | :--- |
| **Tier 1: Code & Manifests** | **Git Repository** | Pipeline code, docs, prompt templates, `jobs/<job_id>/job.yaml` | Version-controlled via Git |
| **Tier 2: Permanent Asset Library** | **Google Drive** (`rclone`) | Reusable music tracks, animation loops, character refs, archived exports | Read/written via `rclone copy/move` (and optional `rclone mount`) |
| **Tier 3: Local Scratch Space** | **Pi 5 `workspace_media/`** | Only the active job currently being rendered/uploaded | Automatically purged after cloud archival |

### Why `rclone` Instead of NFS?
Google Drive does not natively support NFS. On Raspberry Pi 5 (ARM64 Linux), `rclone` provides both:
1. **`rclone copy` / `rclone move` (Primary Pipeline Mode):** Stages only the active job onto local disk before running `ffmpeg`, preventing network hiccups from corrupting renders, then archives and cleans local disk upon completion.
2. **`rclone mount` (Optional Browse Mode):** Mounts Google Drive via FUSE (e.g., `/mnt/gdrive` with `--vfs-cache-mode writes`) when browsing or cherry-picking reusable tracks from the library.

---

## 3. Google Drive Storage Layout (`gdrive:/Bob_Media`)

```text
gdrive:/Bob_Media/
├── library/                          # Reusable cross-video assets
│   ├── music/
│   │   ├── pure_jazz/                # Original cozy jazz stems/tracks (.wav/.flac)
│   │   ├── lofi_ambient/             # Original lo-fi / study beats
│   │   ├── anime_remixes/            # Remixed anime tracks
│   │   └── vocal_covers/             # Virtual singer covers & original vocals
│   ├── visuals/
│   │   ├── scenery_loops/            # Reusable seamless hand-drawn anime scenery loops
│   │   ├── intros/                   # Reusable opening animations
│   │   └── character_refs/           # Virtual singer reference sheets (Covers/Originals)
│   └── sfx/                          # Rain ambience, vinyl crackle, Pomodoro chimes
├── inbox/                            # Optional manual drop-in folder for browser downloads
└── archive/                          # Completed jobs organized by job_id
    └── YYYY-MM-DD_<slug>/
        ├── raw/                      # Original clips & audio used in this job
        ├── output/                   # Rendered 16:9 long-form, 9:16 Short, thumbnails
        └── job.yaml                  # Snapshot of the published manifest
```

---

## 4. Raspberry Pi 5 (8GB, ARM64) Optimization Guidelines

- **Avoid Full Re-encoding of Long Videos:** Encode the short intro clip (3–8s) and seamless loop clip (5–10s) once to identical H.264/AAC specs (`1920x1080`, `30fps`, `yuv420p`, `48kHz`). Concatenate and loop using `ffmpeg -stream_loop` with `-c:v copy`, reducing a 1-hour render from ~30+ minutes to seconds.
- **Pomodoro Timer Efficiency:** For Pomodoro videos with a ticking timer overlay, use hardware-friendly presets (`-preset veryfast`, low-overhead `drawtext` or pre-rendered timer overlay track) or keep the timer as a lightweight alpha-channel overlay composited cleanly.
- **Storage Longevity:** Keep local scratch usage minimal (1 active job at a time). If running 24/7 daily renders, attaching a USB 3.0 SSD or NVMe HAT for `workspace_media/` is recommended to reduce microSD wear.
- **Persistent Browser Profiles:** Store Chromium profiles outside Git (e.g., `browser_profiles/ultra_1/` .. `ultra_5/`) so Google Ultra AI sessions remain signed in without repeated logins.
