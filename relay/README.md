# Relay

The relay is a standalone Python helper that serves a starting-point HLS playlist for the newest GCores FM program.

## What it does

GCores' own page plays a program from a position derived from its publication time: `(now - published_at) mod duration`. The relay reads the newest GCores FM program metadata from the public GCores API, resolves its HLS segment list, and serves a playlist whose first segment contains the current broadcast position. It then continues to the end of the program, wraps once, and ends with `#EXT-X-ENDLIST`. Audio segments remain on the GCores CDN; the relay does not proxy or store them.

## How it is wired

The relay is a separate process, not a plugin loaded by the parent mod. The parent mod reads its internet-radio stream list and plays the relay URL as a live stream. The root [`README.md`](../README.md) explains the stream-list line and the parent-mod setting that makes the stream a station.

The relay exposes two routes:

- `GET /health` returns `ok`.
- `GET /live.m3u8` returns the current-position HLS playlist.

Any other path returns 404. The relay listens on `127.0.0.1` by default.

## Configuration

| Setting | Default | Notes |
| --- | --- | --- |
| Host | `127.0.0.1` | Use the default loopback address; the relay has no authentication |
| Port | `38467` | Change with `--port`; change the parent-mod stream line to match |
| Cache | `relay/cache/latest-edition.json` | Generated at runtime; not part of the repository |
| Cache lifetime | 300 seconds | The relay refreshes a stale cached program in the background |

Command-line options:

```text
python3 relay/relay.py --host 127.0.0.1 --port 38467
```

## Where it installs

Nothing is copied into the parent mod by this component. Run it from this checkout. At runtime it creates its cache under `relay/cache/`, which is ignored by Git. The only parent-mod change described by this project is adding the stream line shown in the root README.

## Run

```bash
python3 relay/relay.py --port 38467
```

Leave the process running while the station is in use. The relay logs its listen address and requests to standard error. Stop it with Ctrl+C. The cache file can be deleted while the relay is stopped; it is rebuilt on the next request.

## Tests

Run the relay tests from the repository root:

```bash
python3 -m unittest discover -s relay/tests -v
```

Expected result: 8 tests passed. The tests use synthetic editions and do not require network access.

## Limits

- The first uncached request waits for the public GCores API and HLS playlist; later requests use the cache until it expires.
- If the public GCores API or CDN changes or becomes unavailable, the relay cannot supply a playlist. No program content is redistributed with this project.
- The relay serves only the current-position playlist. It does not provide seeking within a program, track controls, lyrics, or station artwork.
- The relay was tested on Linux with Python 3.14.10. Other platforms and runtimes are not tested.
