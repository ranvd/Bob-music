# Bob — Global Cozy Anime Music & Pomodoro Automation Pipeline

An end-to-end, Git-tracked automation pipeline designed to run on a **Raspberry Pi 5 (8GB, ARM64 Linux)** for producing and cross-posting global-market cozy anime music videos, Pomodoro study sessions, anime remixes, and virtual-singer covers across **YouTube (Long-form + Shorts)**, **X**, and **Instagram**.

## Core Architecture Highlights

- **Zero LLM API Cost for Copywriting:** All English SEO titles, descriptions, tracklist timestamps, hashtags, and social copy are generated directly by the agent and stored in Git-tracked `jobs/<job_id>/job.yaml` manifests.
- **Browser-First Media Generation:** Uses Google Ultra AI plan tools (**Flow**, **Flow Music**, **Google Colab**) via Chromium for heavy media creation, preserving API credits as an untouched reserve.
- **3-Tier Storage (Pi 5 Space-Safe):**
  1. **Git Repository:** Code, documentation, prompt templates, and lightweight `job.yaml` manifests.
  2. **Google Drive (via `rclone`):** Permanent media library (`music/`, `visuals/`, `archive/`).
  3. **Pi 5 Local Scratch (`workspace_media/`):** Holds only the active job during `ffmpeg` assembly and upload; automatically archived to Google Drive and cleaned up afterward.
- **Raspberry Pi 5 Fast Rendering:** Uses `ffmpeg` stream-copy looping (`-stream_loop` + `-c:v copy`) for long-form videos so 1-hour 1080p renders finish rapidly without overheating ARM64 CPUs.

## Repository Layout

```text
Bob/
├── AGENTS.md                   # Agent behavioral rules & project guidelines
├── README.md                   # Project overview & setup guide
├── pyproject.toml              # Lightweight ARM64-friendly Python dependencies
├── docs/
│   ├── architecture.md         # System architecture, 3-tier storage & Google Drive layout
│   ├── content_strategy.md     # 4 playlists, visual casting rules, copyright & funnel strategy
│   └── character_bible.md      # Virtual anime female singer profile (Covers & Originals)
├── config/
│   ├── channel.example.yaml        # Channel identity, YouTube playlist IDs, engagement rules
│   ├── storage.example.yaml        # Local scratch dir & rclone Google Drive paths
│   ├── video_profiles.example.yaml # Extensible ffmpeg profiles per video type
│   └── accounts.example.yaml       # Credential template -> copy to accounts.yaml (git-ignored)
├── prompts/                        # Reusable English prompts for Flow & Flow Music
│   ├── pure_music.md
│   ├── pomodoro.md
│   ├── anime_remix.md
│   └── vocal_cover.md
├── pipeline/                       # Core Python automation modules
│   ├── storage/                    # Local scratch + rclone Google Drive archival
│   ├── render/                     # Plugin-based ffmpeg renderers (long-form, Pomodoro, Shorts)
│   ├── browser/                    # Chromium automation helpers for Flow / Flow Music
│   ├── publish/                    # YouTube, X, and Instagram cross-posting
│   └── engage/                     # Community comment monitoring & replies (YouTube / X / IG)
├── jobs/                       # Git-tracked per-video manifests (job.yaml)
│   └── _template/job.yaml
└── workspace_media/            # Local scratch space (git-ignored, cleaned after archive)
```

## Quick Setup (Dev Machine & Raspberry Pi 5)

### 1. System Dependencies (Debian / Raspberry Pi OS ARM64)
```bash
sudo apt update && sudo apt install -y git python3 python3-venv ffmpeg rclone chromium
```

### 2. Python Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 3. Configure `rclone` for Google Drive
```bash
rclone config
# Create a Google Drive remote named "gdrive" (matching config/channel.yaml)
rclone lsd gdrive:
```

### 4. Configure Channel, Storage, Profiles & Credentials (Secure)
```bash
cp config/channel.example.yaml config/channel.yaml
cp config/storage.example.yaml config/storage.yaml
cp config/video_profiles.example.yaml config/video_profiles.yaml
cp config/accounts.example.yaml config/accounts.yaml
chmod 600 config/accounts.yaml
```
> **Security Note:** `config/accounts.yaml`, OAuth tokens, and browser profiles are strictly excluded via `.gitignore`. Never commit real passwords, cookies, or API secrets to Git.

## Documentation
- [AmeIro Brand Kit & Account Setup Guide](docs/brand_kit.md)
- [System Architecture & Storage Layout](docs/architecture.md)
- [Google Drive Layout & `rclone` Mount Guide](docs/storage_and_rclone.md)
- [Content Strategy & Product Lines](docs/content_strategy.md)
- [Virtual Singer Character Bible](docs/character_bible.md)
- [ADR 0001: Browser Profile Isolation & Automation Handoff](docs/adr/0001-browser-profile-isolation-and-automation-handoff.md)
