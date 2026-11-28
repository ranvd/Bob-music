# Google Drive Storage Layout & `rclone` Mount Guide (Raspberry Pi 5)

## 1. Partial Mounting vs. Entire Drive
`rclone mount` **does NOT have to mount your entire Google Drive account**. You can mount a single dedicated subfolder (partial space) directly:

```bash
# Mounts ONLY the "Bob_Media" folder from Google Drive (other personal files are not visible here)
rclone mount gdrive:Bob_Media /mnt/bob_gdrive
```

> **Extra Isolation Tip:** If you also want `rclone` itself to be restricted at the API/config level, you can set `root_folder_id` to the `Bob_Media` folder's Google Drive ID inside `rclone config` (Advanced Config). Then `gdrive:` will treat `Bob_Media` as its root.

---

## 2. Defined Google Drive Layout (`gdrive:Bob_Media`)

```text
gdrive:Bob_Media/
├── library/                          # Permanent reusable assets across all videos
│   ├── music/
│   │   ├── pure_jazz/                # Original cozy jazz tracks (.wav / .flac)
│   │   ├── lofi_ambient/             # Original lo-fi & study beats
│   │   ├── anime_remixes/            # Remixed anime tracks
│   │   └── vocal_covers/             # Virtual singer covers & original vocals
│   ├── visuals/
│   │   ├── scenery_loops/            # Seamless 16:9 hand-drawn anime loops (Pure Music / Pomodoro)
│   │   ├── intros/                   # 3-8s opening animations
│   │   ├── anime_scenes/             # Anime-specific visuals for Remix videos
│   │   └── character_refs/           # Virtual singer reference sheets (Covers / Originals only)
│   └── sfx/                          # Rain ambience, vinyl crackle, Pomodoro bell chimes
├── inbox/                            # Drop-in staging folder for raw browser downloads
└── archive/                          # Published video packages (one folder per job_id)
    └── YYYY-MM-DD_<slug>/
        ├── raw/                      # Source clips & tracks used for that release
        ├── output/                   # Rendered 16:9 long-form, 9:16 Short, thumbnail
        └── job.yaml                  # Snapshot of the published job manifest
```

---

## 3. Recommended `rclone mount` Command for Raspberry Pi 5 (8GB)

### Create the Local Mount Point & Cache Directory
```bash
sudo mkdir -p /mnt/bob_gdrive
sudo chown -R "$USER:$USER" /mnt/bob_gdrive
mkdir -p ~/.cache/rclone-vfs
```

### Run the Mount (Subfolder Only, Pi 5 Safe Cache Limits)
```bash
rclone mount gdrive:Bob_Media /mnt/bob_gdrive \
  --vfs-cache-mode writes \
  --cache-dir "$HOME/.cache/rclone-vfs" \
  --vfs-cache-max-size 4G \
  --vfs-cache-max-age 1h \
  --dir-cache-time 5m \
  --poll-interval 1m \
  --buffer-size 32M \
  --transfers 4 \
  --daemon
```

### Key Flag Explanations
- `gdrive:Bob_Media`: Mounts **only** the `Bob_Media` subfolder instead of the whole Google Drive.
- `--vfs-cache-mode writes`: Caches written files locally before uploading to Google Drive, ensuring reliable writes and smooth playback/reads.
- `--vfs-cache-max-size 4G` & `--vfs-cache-max-age 1h`: Caps local disk cache at 4GB and auto-evicts files after 1 hour so the Raspberry Pi 5 never runs out of storage.
- `--buffer-size 32M`: Keeps RAM usage low on Pi 5 (8GB) even with concurrent streams.
- `--daemon`: Runs cleanly in the background.

### Unmount Safely
```bash
fusermount -u /mnt/bob_gdrive
```

---

## 4. Auto-Mount on Boot (`systemd` User Service on Raspberry Pi 5)

Create `~/.config/systemd/user/bob-gdrive.service`:

```ini
[Unit]
Description=Mount Bob_Media from Google Drive via rclone
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
ExecStart=/usr/bin/rclone mount gdrive:Bob_Media /mnt/bob_gdrive \
  --vfs-cache-mode writes \
  --cache-dir %h/.cache/rclone-vfs \
  --vfs-cache-max-size 4G \
  --vfs-cache-max-age 1h \
  --dir-cache-time 5m \
  --poll-interval 1m \
  --buffer-size 32M
ExecStop=/bin/fusermount -u /mnt/bob_gdrive
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

Enable and start it:
```bash
systemctl --user daemon-reload
systemctl --user enable --now bob-gdrive.service
systemctl --user status bob-gdrive.service
```

---

## 5. Best Practice: When to Use `mount` vs `copy/move`
- **Use `/mnt/bob_gdrive` (`rclone mount`)** for browsing existing assets, picking reusable music/loops from `library/`, and checking archived releases.
- **Use Pi 5 local `workspace_media/` + `rclone move`** when running heavy `ffmpeg` renders: stage the active job's inputs locally, render to local disk, upload to YouTube/X/IG, then `rclone move` the finished outputs to `gdrive:Bob_Media/archive/<job_id>/` and delete the local scratch folder.
