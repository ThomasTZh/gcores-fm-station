# GCores FM station pack

<p align="center">
  <a href="README.md">简体中文</a> · <a href="README.en.md">English</a>
</p>

This repository is a small add-on for the parent Custom Radio station mod. It adds GCores FM and starts each program at the point the public broadcast is currently playing. It does not contain program audio, station artwork, or the parent mod.

## Purpose and gaps

The parent Custom Radio station mod can play internet-radio streams [1], but it opens an HLS playlist at its first segment. GCores FM publishes long programs that its own site plays from a position calculated from the program's publication time and then loops. This add-on serves the parent mod a playlist that starts at that current position, so the station joins the program where listeners on the official page hear it [2].

## Features

- Adds `GCores FM` through the parent mod's internet-radio stream list (`streams.txt`); the parent mod creates and owns the station entry.
- Resolves the newest GCores FM program through GCores' public API and serves `/live.m3u8` from the current broadcast position.
- Continues to the end of the program, wraps once, and ends the playlist with `#EXT-X-ENDLIST`.
- Caches only program metadata, meaning segment durations and URLs, in a local file. Audio segments stay on the GCores CDN.
- Serves only `/health` and `/live.m3u8`, on the loopback interface by default.
- Includes unit tests for playlist parsing, live-position calculation, wrapping, caching, and HTTP behavior.

## Not for / limitations

- Requires the parent Custom Radio station mod to be installed separately. This repository does not install a standalone radio application and does not modify the parent mod's files.
- The parent mod must be set to its multiple-stations mode for GCores FM to appear as its own station.
- Requires network access to the public GCores endpoints. Those endpoints can change or become unavailable; no program content is cached in this repository.
- The parent mod is tested at version 2.0.3. Other parent versions are not tested.
- The relay is tested on Linux with Python 3.14.10. Other operating systems and Python versions are not tested.
- The relay binds to `127.0.0.1` by default and has no authentication. Do not expose it to other machines.
- No GCores artwork is included, so the station uses the parent mod's default artwork. The station name identifies the public service; this project is unofficial and not affiliated with or endorsed by GCores.

### Known issue: second native radio voice

A second native radio voice can occasionally appear while GCores FM is playing. Both voices then play the same program at once, with one about half a second behind the other. This is an intermittent behavior of the parent radio mod and has also been observed with other custom stations; the relay is not involved.

Workaround: turn the radio off and back on, or switch to another station and back. Turning the radio off ends both voices.

## Reproduction environment

| Item | Value |
| --- | --- |
| Operating system | Linux, x86-64 |
| Language runtime | Python 3.14.10 |
| Parent mod | Custom Radio station mod, version 2.0.3, with internet-radio stream support |
| Direct dependencies | Python standard library only |
| Data | No program files are bundled; public GCores metadata and segment addresses are fetched at runtime |
| Network | Access to the public GCores API and CDN |

## Install and run

1. Obtain this repository and enter it:

   ```bash
   git clone https://github.com/ThomasTZh/gcores-fm-station.git
   cd gcores-fm-station
   ```

2. Start the relay on the default loopback address and leave it running:

   ```bash
   python3 relay/relay.py --port 38467
   ```

3. In a second terminal, check the relay:

   ```bash
   curl -fsS http://127.0.0.1:38467/health
   ```

   Expected output:

   ```text
   ok
   ```

   Then check the playlist:

   ```bash
   curl -fsS http://127.0.0.1:38467/live.m3u8 | head
   ```

   Expected output begins with `#EXTM3U`. The first request can take several seconds while the relay contacts the public GCores API.

4. Add the stream entry to the parent mod's internet-radio stream list. The one line from [`examples/parent-stream-entry.txt`](examples/parent-stream-entry.txt) is:

   ```text
   GCores FM=http://127.0.0.1:38467/live.m3u8
   ```

   Put that line in the parent mod's `streams.txt` file in its data directory. The exact data-directory location is determined by the parent mod's own installation.

5. In the parent mod's station settings, enable multiple stations, then restart the parent mod. It will create and manage a station entry for the stream. Select `GCores FM`; it should begin at the current broadcast position.

If port 38467 is already in use, choose another port, start the relay with that port, and use the same port in the stream line.

## Layout

| Component | Path | Contents | Class |
| --- | --- | --- | --- |
| Relay | [`relay/`](relay/) | Local HTTP helper that serves the current-position playlist and health endpoint | Original |
| Relay tests | [`relay/tests/`](relay/tests/) | Unit tests using synthetic editions and HTTP requests | Original |
| Parent stream entry | [`examples/parent-stream-entry.txt`](examples/parent-stream-entry.txt) | One line to add to the parent mod's stream list | Original |
| Parent radio mod | Installed separately | Host mod that displays and plays the stream | Third-party [1] |
| GCores FM | External service | Public programs and audio segments fetched at runtime; not redistributed | Third-party [2] |

## Results

| Check | Command or condition | Outcome |
| --- | --- | --- |
| Unit tests | `python3 -m unittest discover -s relay/tests -v` | 8 tests passed |
| Cold-start relay | No local cache; `python3 relay/relay.py --port 38469`; `GET /health` and `GET /live.m3u8` | `ok`; playlist started with `#EXTM3U` and ended with `#EXT-X-ENDLIST` |
| Parent-mod loading | Development setup with parent mod 2.0.3 and an internet-radio stream entry | GCores FM was loaded as a station from the stream list |
| Fresh parent-mod install from this repository | Not rerun | The parent mod is not bundled; the steps above must be followed in a working parent-mod installation |

## Acknowledgements

The parent Custom Radio station mod by kunaiss provides the station host and the internet-radio stream support used here. No parent-mod code is redistributed in this repository. GCores FM and its programs belong to GCores; this project is unofficial.

## References

[1] [Custom Radio station mod, version 2.0.3](https://github.com/kunaiss/GTA-6-Custom-Radio-Station/releases/tag/v2.0.3), by kunaiss, licensed under GPL-3.0-or-later.

[2] [GCores](https://www.gcores.com/), the public service whose programs the relay locates. This project is not affiliated with GCores.

[3] [GNU General Public License, version 3 or later](https://www.gnu.org/licenses/gpl-3.0.html).

## Licenses

Copyright (C) 2026 ThomasTZh. The original files in this repository are `README.md`, `README.en.md`, `THIRD_PARTY.md`, `.gitignore`, `examples/parent-stream-entry.txt`, `relay/README.md`, `relay/relay.py`, and `relay/tests/test_relay.py`. They are licensed under the GNU General Public License, version 3 or any later version [3]. See [`LICENSE`](LICENSE).

The parent Custom Radio station mod is a separate project under GPL-3.0-or-later and is not included here. GCores FM programs, names, and artwork are not included and remain the property of GCores. Third-party attribution is recorded in [`THIRD_PARTY.md`](THIRD_PARTY.md).
