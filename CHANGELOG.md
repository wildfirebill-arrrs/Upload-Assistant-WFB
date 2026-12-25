# Local fixes and mods

This changelog lists the local changes in this repository. They apply on top of upstream Upload Assistant `73a59d0e`. They do not include upstream changes made before or after that base.

## DarkPeers video naming (v5.4.2-wfb)

- Added DarkPeers naming guide documentation (`docs/darkpeers-naming-guide.md`) with Full Disc/REMUX and Encode/WEB-DL/WEBRip/HDTV templates.
- Linked the guide from `README.md` and `docs/home.md`.
- Implemented DarkPeers video naming rules for MOVIE/TV using `build_video_name` with `DARKPEERS_NAME_RULES`.
- Verified the rejected upload example produces the correct name: `The Groomsmen: First Look 2024 1080p BluRay AAC 2.0 x264`.
- Version label set to `v5.4.2-wfb` for the local release.

## Configuration and WebUI

- WebUI config editor: fixed a bug where UTF-8 symbols shifted the saved value and corrupted `custom_signature`.
- WebUI config editor: optional settings with a `None` default can now be saved. Text numbers are converted to the right type.
- Added the `DEFAULT.predb_club_api_key` config option and its validator entry.
- Added the `ULCX.unwrap_single_file_folder` tracker option, with example config and validator support.
- WebUI tracker favicon URLs are relative, so they work under the `/fileiplay/` path prefix.
- WebUI BBCode preview: added a fallback when DOMPurify is missing and when the UNIT3D parser is not loaded.
- WebUI previews and tracker descriptions: remove lines that mention other tracker names.
- WebUI poster URL: add the app base path when the poster URL starts with `/api/`.
- Version label set to `v5.4.1-wfb` for the local release.

## WebUI automatic retry

- After a WebUI upload finishes, trackers with status `failed` retry automatically after a set delay.
- Accepted, skipped, duplicate and hard-blocked trackers are not retried.
- The retry uses the same path as the manual retry button and reuses the prepared screenshots and description.
- Added `DEFAULT.webui_auto_retry_delay` (minutes, `0` disables) and `DEFAULT.webui_auto_retry_attempts` (maximum automatic retries per upload item), with config validation and WebUI settings.

## WebUI file browser

- Added sort options "Uploaded First" and "Not Uploaded First".
- The browse API marks each file and folder with `uploaded` from the local upload history. A path counts as uploaded when a history entry has outcome `success`.
- Added an "Uploaded" badge, and a "Not uploaded" label when an uploaded sort is active.
- The new sort choice is saved in the browser like the other sort options.

## Upload workflow and duplicates

- ULCX: upload only the inner file when a release folder holds one file. Can be turned off with `unwrap_single_file_folder`.
- SEEDPOOL: block releases below 1080p with no bypass.
- SEEDPOOL: when a folder has exactly two videos, the SEEDPOOL torrent contains only the largest video file.
- SEEDPOOL: dupe check allows different releases and blocks exact renamed releases.
- Encode settings recovery: read x264/x265 settings from sidecar NFO, log and text files and write them into `MediaInfo.json` and `MEDIAINFO_CLEANPATH.txt` before validation. Video files and torrent contents are not changed.
- PeerGarden: show all related site candidates and let the user pick the exact renamed duplicates.
- Added a `no_bypass` hard-block flag. A hard block cannot be skipped by the interactive duplicate prompt or by unattended mode.
- YUSCENE: expanded the banned release group list (adds BlackTV, CREATiVE24, DVL, D3US/B3LLUM, Lootera, PixelPandaJ, and others).
- YUSCENE: allow the Radarr group only when the release is over 4 GB and has at least 4000 kb/s video bitrate.
- YUSCENE: block renamed files and folders with no override.
- DREADVAULT: horror-only rule is now a hard block. Added explicit allowed and rejected title lists.
- DREADVAULT: banned release groups are a hard block with no bypass.
- Added PreDB search sources `api.predb.net`, `predb.pw` and `predb.club`. `predb.club` uses an API key when set. A failure on one source does not stop the other sources.

## Tracker fixes

### SeedCore

- Release slot check uses SeedCore's `/api/torrents/check-slot` answer together with the local slot rules.
- Local slot fallback uses one slot for each release class (Remux, Encode, WEB-DL) and dynamic range (SDR, HDR, Dolby Vision). TV episodes and season packs have separate slots. RO types share the slot of their non-RO pair.
- Same-slot duplicates are a hard block with no interactive override.
- A release without a release group gets `-nogroup` added to its name.
- Release names include the audio codec: when the original file name with a group tag has no audio codec and Upload Assistant found one, use Upload Assistant's name.
- Skip low-bitrate video before upload: 720p under 1.5 Mbps, 1080p under 3 Mbps, 2160p under 8 Mbps, for all codecs.
- Reject names with hardcoded subtitle markers: `HC`, `HARDSUB`, `HARDSUBS`, `HARDCODEDSUB`.
- Reject CAM, TS, telesync, telecine, screener and upscaled releases, and movies or TV with archive files.
- Hold uploads with fewer than 6 screenshots.
- Description screenshots use clickable `[img=350]` thumbnails.
- Removed `Commie` and `SubsPlease` from the banned group fallback list.

### OnlyEncodes

- If a release has no group or has an invalid group tag, use the account username as the release group.
- Read the username from the optional `ONLYENCODES.username` config value first, then from `GET /api/user` with the API key.
- Fall back to `-NOGRP` when no username is found.

### UNIT3D

- Upload failures now include the site's field errors from the response `data` field in the log and status message.

### DarkPeers

- Added missing groups to the banned group fallback list: BlackTV, EVO, HDT, RTBYTES, SHOWTiME, TWA, TWASERiES.
- Hard blocks for prerelease content, screenshot count outside 3-6, and sidecar subtitle or NFO files in the torrent.
- Allow the Voices38 raw ISO exception.
- Descriptions rewrite every image tag to `[img=350]`, including logos and covers.

### HD-Space

- Hard blocks for:
  - resolution below 720p
  - fewer than 3 screenshots
  - codecs other than MPEG-2, VC-1, AVC/H.264/x264 and HEVC/H.265/x265
  - BRRip, XviD, R5 and RC releases
- Duplicate limits: 3 for 720p, 3 for 1080p, 2 for Remux and 2 for Blu-ray. These limits cannot be bypassed.
- Torrent and display names have all dots removed, for example `5.1` becomes `5 1`.
- MediaInfo is wrapped in `[code]` instead of `[pre]`.

### Nightbloom

- Always send the full MediaInfo report, including General and Unique ID. Derive a stable Unique ID when the container does not provide one. The media file is not changed.
- Add `Language: English` to the Audio section of the report when Upload Assistant infers English audio.
- Detect the streaming service from a sidecar NFO when the file name has no service tag.
- If no service can be found, add `service not stated in source` to the description.

## Tests

- Added and updated tests for SeedCore, OnlyEncodes, DarkPeers and UNIT3D validation details.
- Added tests for upload history paths, browse API uploaded flags and the WebUI file browser sort.
- Added tests for SeedCore audio-codec names and WebUI automatic retry.
