<p align="center">
  <img src="docs/screenshots/icon.png" alt="Sonalis icon" width="84" />
</p>

<h1 align="center">Sonalis</h1>

<p align="center">
  Self-hosted single-track downloader, library maintenance tool, and web player for Jellyfin.
</p>

<p align="center">
  <a href="#install"><strong>Install</strong></a> ·
  <a href="#features">Features</a> ·
  <a href="#ios-companion">iOS app</a> ·
  <a href="docs/SETTINGS.md">Settings guide</a> ·
  <a href="#security">Security</a>
</p>

<p align="center">
  <a href="https://github.com/giulio177/sonalis/releases"><img src="https://img.shields.io/github/v/release/giulio177/sonalis?sort=semver" alt="Release" /></a>
  <a href="https://github.com/giulio177/sonalis/actions/workflows/docker.yml"><img src="https://img.shields.io/github/actions/workflows/docker.yml/badge.svg?branch=main" alt="Docker image" /></a>
  <a href="https://github.com/giulio177/sonalis-ios"><img src="https://img.shields.io/github/v/release/giulio177/sonalis-ios?sort=semver&label=iOS%20app" alt="iOS app" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT" /></a>
  <a href="https://buymeacoffee.com/giulio17"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" /></a>
</p>

<p align="center">
  <img src="docs/screenshots/hero.png" alt="Sonalis web app and iOS companion" width="100%" />
</p>

Search and preview single tracks, download them in Lidarr-compatible layout with embedded cover art and synced `.lrc` lyrics, and play your Jellyfin library across web and iPhone.

## Overview

Album-oriented managers like Lidarr work well for full discographies, but leave gaps when you only want one song, a quick preview, or clean lyrics. Sonalis runs alongside them against the same library folder:

| Capability | How Sonalis handles it |
| --- | --- |
| Single-track requests | Search Deezer/iTunes metadata, preview audio first, and download one song without pulling a full album. |
| Lidarr-compatible layout | Writes `Album Artist/Album (Year)/Album Artist - Album - NN - Title.mp3` with multi-value artist tags and embedded cover art. |
| Synchronized lyrics | Fetches `.lrc` sidecars from LRCLIB on download or on demand for existing library tracks. |
| Fast Jellyfin indexing | Refreshes only the affected album folder in Jellyfin instead of triggering a full library rescan. |
| Integrated playback | Stream your Jellyfin library with synced lyrics, crossfade, queue management, and two-way listening history sync. |
| Hardened container | Single multi-arch image (`linux/amd64`, `linux/arm64`), non-root, `read_only: true`, `cap_drop: ALL`, tested in CI before release. |

## Features

### Search, preview, and download

- **Catalog search with previews**: listen before downloading; tracks already in your Jellyfin library are flagged automatically.
- **Duration-matched downloads**: matches upload length to catalog duration to skip video intros and outros, or accepts a direct YouTube / YouTube Music link.
- **Album and artist completion**: inspect missing tracks on library albums and missing releases on artist pages, aligning track numbers to your library edition.
- **Live queue and playlist sync**: track download progress, cancel or retry, save straight to a Jellyfin playlist, or sync a playlist from CSV.
- **Recommendations**: "Picked for you" feed weighted by listening completion rate, history, and owned playlists.

<p align="center">
  <img src="docs/screenshots/search-download.webp" alt="Preview a track, follow its download in Activity, then play it from the Jellyfin library with synced lyrics" width="900" />
  <br />
  <sub>Search and preview a track, follow the download in Activity, then play it from Jellyfin with synced lyrics.</sub>
</p>

### Playback and cross-device sync

- **Built-in Jellyfin player**: direct play with fallback transcode, synced `.lrc` display, crossfade (1-12 s), repeat, and drag-to-reorder queue.
- **Shared playback**: web and iOS clients of the same account share the active queue, track, and position over WebSocket, with one-click device handoff.
- **Playlists and listening stats**: create, reorder, and deduplicate Jellyfin playlists; two-way listening history sync and per-user stats across Jellyfin clients.
- **Multi-user and guest access**: Jellyfin account authentication with role-based admin controls, optional guest mode, responsive mobile layout, synced accent colors, and English/Italian localization.

<p align="center">
  <img src="docs/screenshots/shared-playback.webp" alt="Transfer playback between the web player and iPhone while both clients follow the same track" width="900" />
  <br />
  <sub>Hand off playback between the web player and the iOS app while both clients stay in sync.</sub>
</p>

### Library maintenance (administrators)

#### Lossless waveform trim

Cut intros, outros, or silence directly on the waveform without re-encoding (`ffmpeg -c copy`). Synced `.lrc` timestamps shift automatically to match the cut, and the original file is backed up for 30 days.

<p align="center">
  <img src="docs/screenshots/trim-audio.webp" alt="Move the start marker and preview the cut before trimming the audio file" width="900" />
  <br />
  <sub>Set trim markers on the waveform, preview the cut, and save losslessly.</sub>
</p>

#### Synced lyrics editor

Search LRCLIB and pick a match, paste or import `.lrc`/plain text, shift timings for the whole track, or tap-time lines live while the song plays. Administrators can optionally enable lyrics editing for all Jellyfin accounts.

<p align="center">
  <img src="docs/screenshots/lyrics-editor.webp" alt="Shift synced lyrics while the track plays in the web player" width="900" />
  <br />
  <sub>Adjust lyric timing live during playback and save directly to the library sidecar.</sub>
</p>

#### More library tools

- **Audio replacement**: swap a mismatched audio file from catalog search or an exact YouTube URL while keeping tags, cover art, lyrics, and playlist entries.
- **Constant bitrate MP3**: new downloads encode at 320 kbps CBR for accurate streaming seeks, with an optional background converter for existing VBR MP3s.
- **Library import, health checks, and aliases**: reorganize folders or browser uploads keeping the highest-quality copy, scan for tag/folder mismatches, and map former artist names.

## iOS companion

A native iPhone client is maintained in a separate repository: [giulio177/sonalis-ios](https://github.com/giulio177/sonalis-ios).

- **Scope**: iPhone only, requires iOS 26+. No Android or iPad build.
- **Distribution**: distributed via [SideStore](https://sidestore.io) / [AltStore](https://altstore.io) (free Apple ID supported; not on the App Store).
- **Capabilities**: browse your Jellyfin library, request tracks (including from YouTube links), cache tracks/albums/playlists with lyrics for offline playback, and share live playback with the web app.

## Install

Requirements: Docker Engine with Compose v2 and a reachable Jellyfin instance.

```sh
mkdir sonalis && cd sonalis
curl -fsSLO https://raw.githubusercontent.com/giulio177/sonalis/main/docker-compose.yml
mkdir -p music backend/data
sudo chown -R 10001:10001 music backend/data
docker compose up -d
```

- Open `http://<server-ip>:8000` and complete the setup wizard.
- Mount the same `music/` folder into Jellyfin's music library. To share an existing library (for example with Lidarr, Jellyfin, Unraid, or TrueNAS), mount its root as `/music` and set `PUID` / `PGID` in `.env` to match the folder owner instead of running `chown`.
- Multi-arch images (`linux/amd64`, `linux/arm64`, including 64-bit Raspberry Pi OS) are published at `ghcr.io/giulio177/sonalis`.

## Configuration

Every in-app setting (web and iOS) is documented in the [settings guide](docs/SETTINGS.md).

### Environment variables

Define these in a `.env` file alongside `docker-compose.yml`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `JELLYFIN_URL` | `http://host.docker.internal:8096` | Jellyfin URL reachable from inside the container. |
| `SONALIS_TAG` | `latest` | Image tag to run. Pin a release such as `0.5.4` for predictable updates. |
| `PUID` / `PGID` | `10001` | Container user and group ID. Match your existing library owner when sharing `/music` with Lidarr or a NAS. |
| `SONALIS_BIND` | `0.0.0.0` | Host bind address for port 8000. Set `127.0.0.1` behind a reverse proxy on the same host. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Reverse proxy IP trusted for `X-Forwarded-*` headers. |
| `SONALIS_SECRET` | (auto-generated) | Encryption key for stored Jellyfin session tokens. If unset, generated at `/app/data/secret.key`. Rotating it only signs users out. |

### Volumes

| Mount | Required | Purpose |
| --- | --- | --- |
| `/music` | Yes | Writable music library root shared with Jellyfin. |
| `/app/data` | Yes | Config, SQLite database, history, backups, and paired CSVs. |
| `/import` | No | Extra folder exposed in **Settings > Library > Import into library**. |
| `/jellyfin-playlists` | No | Jellyfin's `config/data/data/playlists` folder (read-only) to detect playlist owners. |

Jellyfin's API does not expose playlist owners to an API key. Without `/jellyfin-playlists`, ownership is inferred when only one account can see a playlist; otherwise an administrator assigns it.

### Updating

| Tag | Tracks |
| --- | --- |
| `X.Y.Z` | Pinned release (SemVer). |
| `X.Y` | Latest patch in a minor series. |
| `latest` | Latest stable release. |
| `edge` | Current `main` branch. |

Back up `backend/data`, update `SONALIS_TAG` if pinned, then run:

```sh
docker compose pull && docker compose up -d
```

- `GET /api/health` returns the running version and checks `/music` writability.
- To build from source: `docker build -t ghcr.io/giulio177/sonalis:dev ./backend`, then set `SONALIS_TAG=dev`.

## Library tools

Tracks are saved as `Album Artist/Album (Year)/Album Artist - Album - NN - Title.mp3`.

- Existing artist and album folders are reused; duplicate checks compare title tags (version qualifiers like `Instrumental` or `Live` are treated as distinct songs).
- Featured artists are written as separate artist tag values so Jellyfin indexes the track under every credited artist.
- Audio trims, replacements, and lyrics edits keep the previous file in `/app/data/replaced-files/` for 30 days and write an audit log to `/app/data/replaced-files.jsonl`.

### CLI maintenance utilities

Both tools run inside the container as dry-run by default; pass `--apply` to commit changes:

- `python -m app.tools.reorganize_library <folder>`: CLI front end for library import and deduplication.
- `python -m app.tools.tidy_library`: splits combined artist credits, merges year-split album folders, and applies artist aliases (`--alias "Old Name=New Name"`, `--undo <manifest>`).

## Security

- **Network exposure**: the container serves plain HTTP on port 8000. Keep it on a LAN/VPN (Tailscale, WireGuard) or terminate TLS at a reverse proxy.
- **Container hardening**: runs non-root with `read_only: true`, `no-new-privileges:true`, and `cap_drop: ALL`.
- **Session and token handling**: browsers receive an opaque `HttpOnly`, `SameSite=Lax` cookie; native clients use bearer tokens. Per-user Jellyfin tokens are stored Fernet-encrypted in SQLite, never sent to clients, and revoked in Jellyfin on logout or expiry.
- **Secret isolation**: set `SONALIS_SECRET` in `.env` so a backup of `backend/data` alone cannot decrypt stored tokens.
- **Server-side authorization**: playlist mutations, library tools, and cross-user history enforce server-verified Jellyfin roles and ownership.

## Limitations

Sonalis is under active beta development:

- **Single-instance design**: sessions and history use SQLite, and shared playback state lives in memory. Run a single backend process; restarts clear the active shared queue and mark in-flight downloads for manual retry.
- **External sources**: metadata search and downloads rely on Deezer, iTunes, LRCLIB, and `yt-dlp`; upstream changes can temporarily affect downloads until updated.
- **Backups**: automatic database backups are not built in; include `backend/data` in your host backup routine.

## Support and license

Sonalis is free, open-source software under the [MIT License](LICENSE). Bug reports and feedback in [Issues](https://github.com/giulio177/sonalis/issues) are welcome. If you find it useful, you can [buy me a coffee](https://buymeacoffee.com/giulio17).

Sonalis is an independent project and is not affiliated with Jellyfin. Only download content you have the right to access and store.
