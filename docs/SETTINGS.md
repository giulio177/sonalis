# Sonalis settings guide

Every setting in the Sonalis web app and the Sonalis iOS app, with the problem it solves, what it does, and who can change it.

[Account](#account) · [Preferences](#preferences) · [This iPhone](#this-iphone-ios) · [Server](#server-administrators) · [Library](#library-administrators)

Both apps use the same groups. The iOS app opens Settings on a list of pages (This iPhone, Preferences, and for administrators Server and Library); the web app shows the same groups as sections of one page.

## Where a setting is saved

| Scope | Meaning |
| --- | --- |
| **Account** | Saved on the server for your account. The web app and every iPhone signed in as you use it, and changes reach open devices at once. |
| **Server** | Saved on the server for everyone. Only administrators change it. |
| **Device** | Saved on this iPhone or in this browser only. |

Changes to account settings made on an iPhone without a connection are kept and sent when the server is reachable again.

## Account

### Switch account and Sign out

| | |
| --- | --- |
| Where | Web: top of Settings. iOS: bottom of Settings. |
| Scope | Device |

- **Why**: several people share one Sonalis server, often on the same computer.
- **What it does**: Sign out ends the session on this device only. Switch account (web) signs in as another Jellyfin user without signing out first.
- **Notes**: on the iPhone, signing out stops playback. Downloaded songs stay on the iPhone.

## Preferences

Web: Settings > Preferences. iOS: Settings > Preferences.

### Language

| | |
| --- | --- |
| Where | Web and iOS: Preferences |
| Scope | Server (web), Device (iOS) |

- **Why**: the family uses Sonalis in English and Italian.
- **What it does**: sets the interface language. The web app keeps one language on the server. The iOS app follows the iPhone language unless you pick one; a choice made in the app is also sent to the server.
- **Notes**: translations are managed with Crowdin; English is the default.

### Accent color

| | |
| --- | --- |
| Where | Web and iOS: Preferences |
| Scope | Account |

- **Why**: lets each person make the app their own and tell accounts apart at a glance.
- **What it does**: colors the logo, buttons, progress bars, and highlights. Pick a preset or keep the server default.
- **Notes**: the server default is chosen by an administrator in the setup wizard. Guests keep their color in the browser only.

### Crossfade

| | |
| --- | --- |
| Where | Web and iOS: Preferences |
| Scope | Account |

- **Why**: the silence between songs breaks the flow of a playlist or a party queue.
- **What it does**: the end of each song fades out while the next one fades in, over 1 to 12 seconds. Off plays songs back to back.
- **Notes**:
  - Skipped when repeating one song, on the last song without repeat all, for catalog previews, and for songs too short for two fades.
  - Any skip, seek, or pause during a fade cancels it.
  - The web app and the iOS app use the same logic, so a fade sounds the same on both.

## This iPhone (iOS)

Settings that belong to one iPhone: Settings > This iPhone.

### Server addresses

| | |
| --- | --- |
| Where | iOS: This iPhone > Server |
| Scope | Device |

- **Why**: the same server is reached at a home address, over a VPN such as Tailscale, or through a domain, depending on where you are. A VPN can also get stuck while you are at home.
- **What it does**: keeps a list of addresses of the same server, each marked Home network or Outside. With **Automatic selection** on (default), the app uses the first home network address that answers, else the first other one that answers. Turn it off (or choose **Use this address** in an address menu) to stay fixed on one address. The checkmark shows the address in use.
- **When it checks**: while Automatic selection is on, at launch, back in the foreground, when the network changes (Wi-Fi, cellular, VPN), when the address in use stops answering, and when a song fails to stream (playback then continues on the new address).
- **Notes**:
  - Add address: you stay signed in when the address leads to the same Sonalis server; another server asks you to sign in there.
  - New private IPs (`192.168.x.x`, `10.x.x.x`, `172.16-31.x.x`) and `.local` names start as Home network; others as Outside. Tap an address to change it or remove it.
  - An `http://` address without a port is also tried on port `8000`.
  - Status shows whether the server answers right now.

### Stabilize volume

| | |
| --- | --- |
| Where | iOS: This iPhone > Playback |
| Scope | Device |

- **Why**: some songs are much louder or quieter than others, so you kept changing the volume from one song to the next.
- **What it does**: plays every song at a similar loudness. Jellyfin's Audio Normalization task measures each song, and the app turns down loud songs to the level of quieter ones.
- **Notes**:
  - The iPhone cannot play a song above full volume, so quiet songs are never boosted; loud ones are lowered instead. After turning it on, raise the iPhone volume once.
  - Songs Jellyfin has not measured yet play at the library's typical level.
  - Works for downloaded songs offline, once the app has seen their measurement online.
  - Needs Sonalis server 0.3.0 or later and Jellyfin's **Audio Normalization** scheduled task (Dashboard > Scheduled Tasks).

### Downloads

| | |
| --- | --- |
| Where | iOS: This iPhone > Downloads |
| Scope | Device |

- **Why**: music should play on a plane, abroad, or with weak signal, without the server.
- **What it does**: shows the space used by downloaded songs. Remove all downloads deletes every downloaded song from the iPhone.
- **Notes**: songs are in the Files app under On My iPhone > Sonalis. Downloaded songs always play from the iPhone, even online, which saves data.

### Updates

| | |
| --- | --- |
| Where | iOS: This iPhone > Updates |
| Scope | Device |

- **Why**: updating sideloaded apps by hand was too fiddly for family members.
- **What it does**: shows the installed version and checks for a newer one. Sonalis also checks by itself and offers an update at most once a day. Turn on **Nightly updates** (off by default) to receive `main` pre-release builds instead of stable releases only. Choose **Store** (`BariStore (a-Shell mini)`, `BariStore (a-Shell)`, `SideStore`, or `AltStore`) or tap **Detect automatically** to pick the store installed on this iPhone. Update opens the selected store, which installs over the app and keeps your sign-in and downloads.
- **Switch VPN with shortcuts**:
  - **Why**: BariStore and SideStore need a loopback VPN (such as Clash Mi or LocalDevVPN), and iOS runs one VPN at a time, so updating disconnects your usual VPN (such as Tailscale) and it had to be switched back by hand.
  - **What it does**: with it on, Update runs your shortcut `Sonalis Update` (switch to the loopback VPN, then open the Shortcut Input as a URL). The next time you open Sonalis it runs `Sonalis VPN` (connect your usual VPN) and comes back.
  - **Notes**: create both shortcuts once on each iPhone, with exactly these names, or import the ready-made shortcuts in one tap from **Setup & Shortcuts** (also shown automatically on first sign-in).

### Signature

| | |
| --- | --- |
| Where | iOS: This iPhone > Signature |
| Scope | Device |

- **Why**: apps installed with a free Apple ID stop opening after 7 days, often without warning.
- **What it does**: shows how many days are left before the signature expires, offers **Remind before expiry** (in-app alert once a day when fewer than 3 days remain), and provides **I refreshed the app** to reset the timer to 7 days.
- **Notes**:
  - Profile-only refreshes in BariStore or SideStore update iOS's system profile store without changing the app bundle's `embedded.mobileprovision`. Tap **I refreshed the app**, use the background Shortcuts action **Mark Signature Refreshed** (works even when the iPhone is locked), or open `sonalis://refreshed` to keep the timer accurate.
  - Installing or updating an IPA updates the bundle file automatically. Hidden in builds without a signature.

## Server (administrators)

Web: Settings > Server. iOS: Settings > Server.

### Jellyfin server URL, API key, and Test connection

| | |
| --- | --- |
| Where | Web: Settings > Server. iOS: Server > Jellyfin. |
| Scope | Server |

- **Why**: Sonalis does not keep its own music database. It reads the library, playlists, and accounts from Jellyfin.
- **What it does**: sets the address Sonalis uses to reach Jellyfin and the API key it uses. Test connection checks both and finds the music library folders.
- **Notes**:
  - Create the API key in Jellyfin: Dashboard > Advanced > API Keys.
  - The address must start with `http://` or `https://`. Use the address the Sonalis container can reach, which may differ from the one in your browser.
  - If Jellyfin moves, Sonalis can repair the saved address by itself when the new one answers with the same server ID.
  - Changes apply after Save.

### Default Jellyfin user

| | |
| --- | --- |
| Where | Web: Settings > Server. iOS: Server > Jellyfin. |
| Scope | Server |

- **Why**: guests have no Jellyfin account, but the library and playlists are read through one.
- **What it does**: chooses the Jellyfin user whose library and playlists are used when nobody is signed in.
- **Notes**: No default user keeps guests out of personal playlists.

### Music library folder

| | |
| --- | --- |
| Where | Web: Settings > Server. iOS: Server > Jellyfin. |
| Scope | Server |

- **Why**: downloaded songs must land in the folder Jellyfin scans, or they never appear in the library.
- **What it does**: the folder where Sonalis saves downloaded songs and looks for `.lrc` lyrics files.
- **Notes**:
  - In Docker it must match the mounted music volume (`/music` in the example compose file). An explicit `MUSIC_OUTPUT_DIR` environment value always wins.
  - The iOS app shows whether the folder exists on the server.

### Run the setup wizard again (web)

- **Why**: the quickest way to fix a server that moved or a lost API key.
- **What it does**: reopens the first-run wizard with the Jellyfin address, API key, music folder, language, and default accent color.

### Users can edit lyrics

| | |
| --- | --- |
| Where | Web: Settings > Server. iOS: Server > Permissions. |
| Scope | Server |

- **Why**: lyrics files are shared by everyone, so by default only administrators may change them. Some families want everyone to fix a line that comes in late.
- **What it does**: lets every Jellyfin account use the lyrics editor in the web app (Edit lyrics in the lyrics view) and the iOS app (Edit lyrics in the full player's menu): search LRCLIB and pick a result, paste or import your own, add, delete, and time lines, save with or without times, or delete wrong lyrics. Administrators always can.
- **Notes**: guests can never edit lyrics. Off by default. Synced lyrics are saved as `.lrc` next to the song, lyrics without times as `.txt`; the replaced or deleted file is kept on the server for 30 days.

### Show other users' activity

| | |
| --- | --- |
| Where | Web: Settings > Server > Administrator visibility. iOS: Server > Other users. |
| Scope | Account |

- **Why**: an administrator sometimes needs to check another person's downloads or playlists, but does not want them in every list all the time.
- **What it does**: shows or hides the controls for viewing other users' activity and playlists.
- **Notes**: it only changes what you see.

## Library (administrators)

Web: Settings > Library. iOS: Settings > Library (constant bitrate MP3 and artist aliases).

### Constant bitrate MP3

| | |
| --- | --- |
| Where | Web: Settings > Library. iOS: Library. |
| Scope | Server |

- **Why**: a variable bitrate MP3 has no exact time-to-byte map, so an app streaming it can only estimate where a seek lands (iOS lands seconds off, which shifts synced lyrics). A constant bitrate MP3 seeks exactly.
- **What it does**: converts the library's variable bitrate MP3 files to 320 kbps constant bitrate in the background: at startup, then every 6 hours, one file at a time at low CPU priority. Each file keeps its path, tags, cover, and lyrics, so Jellyfin, playlists, and favorites are unchanged.
- **Notes**:
  - Off by default. New downloads are always 320 kbps constant bitrate.
  - The previous files are kept in `/app/data/replaced-files/` for 30 days and logged in `replaced-files.jsonl`.
  - Files changed in the last 10 minutes wait for the next pass; the conversion pauses while a library import runs. Files that fail are listed in `/app/data/cbr-conversion.json` and retried only after they change.
  - The status line shows the progress since the server started.
  - Files added by hand are converted on the next pass. Until then the iOS app saves a copy of each streamed song while it plays and seeks on that copy.

### Import into library (web)

- **Why**: music you already own, or files from another download tool, rarely follow the library layout, so Jellyfin shows them as separate or broken albums.
- **What it does**: pick a server folder or upload files from your device. Each track is identified, a plan of moves is shown, and nothing moves until you confirm.
- **Notes**:
  - Layout: `Artist/Album (Year)/Artist - Album - NN - Title`.
  - Duplicates: keep the extra copies, or delete them and keep the best quality (FLAC over MP3, then higher bitrate).
  - Matching `.lrc` files move with their tracks. Every import writes a manifest to `/app/data`.
  - The optional `/import` volume (for example a downloads folder) is offered as a source.

### Library health (web)

- **Why**: wrong files hide in a big library, such as an instrumental saved under the original title, or an album filed under the wrong artist.
- **What it does**: scans the tags and lists files whose name, folder, or tags disagree, and files that share a track number. You rename, move, delete, or ignore each one.
- **Notes**: the scan changes nothing on its own. Every fix is logged to `/app/data/library-health.jsonl`. Ignored files stay hidden until ignores are cleared.

### Artist aliases

| | |
| --- | --- |
| Where | Web: Settings > Library. iOS: Library > Artist aliases. |
| Scope | Server |

- **Why**: artists change names (for example `tha Supreme` became `thasup`). The catalog shows old releases under the old name, so they were not matched with the artist in your library.
- **What it does**: maps a former or alternate name, as the catalog shows it, to the name used in your library. Album and artist pages then find those releases, and new downloads are filed under the library name.
- **Notes**: aliases are also added automatically when an album turns up under another name. Existing files can be retagged with `python -m app.tools.tidy_library --alias "Old Name=New Name"`.
