# Agent Rules & Project Guidelines

## Communication & Language
- **Replies to User:** Always reply to the user in **Traditional Chinese (繁體中文)**.
- **Documentation & Code:** Always write all project documentation, READMEs, comments, commit messages, and configuration notes in **English**.

## Target Audience & Content Strategy
- **Global Market:** All YouTube videos, Shorts, X posts, Instagram posts, titles, descriptions, and channel branding must target a **global audience** (English-first, internationally accessible).
- **Visual Style & Casting Rules:** Hand-drawn anime illustration aesthetic across the channel, with flexible casting per product line:
  - **Covers & Original Vocal Songs:** Feature the channel's recurring **anime female virtual character** & signature voice.
  - **Anime Song Remixes:** Use visuals inspired by **that specific anime's character/world** (not the channel's original mascot).
  - **Pure Music & Pomodoro (Long-form):** Do not require the recurring character; use **hand-drawn anime scenery** (e.g., Tokyo cityscapes, cozy rooms, rainy cafés) or **fresh mood-matched anime characters**.
- **Reference Channels:** `@jazzify-y8k`, `@ChillBestSong`, `@LoFi_TOKYOCITY`, `@themuunlofi`, `@Sanctuary・CelticMusic` (`https://www.youtube.com/watch?v=8E2viIRG_No`).
- **Copyright Compliance:** Operate the channel seriously and respect copyright rules. Keep content organized into distinct product lines / playlists:
  1. **Covers & Original Vocal Songs** — Virtual character & signature voice.
  2. **Anime Song Remixes** — Cozy/jazz/lo-fi reinterpretations of anime music.
  3. **Pure Music** — Original instrumental cozy/ambient/jazz music.
  4. **Pomodoro (Tomato Clock)** — Study/work focus timer sessions paired with relaxing music and visuals.

## Infrastructure & Resource Constraints
- **Deployment Target:** Design all scripts, pipelines, and dependencies to run reliably on a **Raspberry Pi 5 (8GB RAM, ARM64 Linux)** and be version-controlled with **Git**.
- **AI Resource Allocation:**
  - **Text, SEO & Copywriting:** Handled directly by the agent itself (no external LLM API calls needed for titles, descriptions, timestamps, hashtags, or social posts).
  - **Heavy Media Generation:** Prioritize **browser-based Google Ultra AI plan tools** (Flow, Flow Music, Google Colab) where quota is abundant.
  - **$40 API Credit:** Keep untouched as an optional reserve; do not spend it on routine pipeline tasks.
