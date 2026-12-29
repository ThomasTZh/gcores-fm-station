#!/usr/bin/env python3
# Copyright (C) 2026 ThomasTZh
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local live-position HLS relay for Gcores FM.

Gcores' own page plays its FM program from a position derived from the edition's
publication time:

    elapsed = (now - published_at) mod media_duration

On media end it loops. The parent radio mod's live streams always open an
HLS playlist at its first segment and cannot seek, so this relay serves a
playlist whose first segment is the one containing Gcores' current live
position. It then continues to the end of the edition, wraps to the beginning,
and finishes after one complete loop.

Only the playlist is generated locally. Audio segments stay on the Gcores CDN.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, List, Optional

API_BASE = "https://www.gcores.com/gapi/v1"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 38467
CACHE_SECONDS = 300.0
RETRY_SECONDS = 60.0
HTTP_TIMEOUT = 20.0
DEFAULT_CACHE_PATH = Path(__file__).resolve().parent / "cache" / "latest-edition.json"


class RelayError(RuntimeError):
    """Gcores API, HLS, or playlist data could not be prepared."""


@dataclass(frozen=True)
class Segment:
    duration: float
    url: str


@dataclass(frozen=True)
class Edition:
    id: str
    title: str
    published_at: str
    published_epoch: float
    hls_url: str
    segments: List[Segment]
    fetched_at: float

    @property
    def duration(self) -> float:
        return sum(segment.duration for segment in self.segments)


def _log(message: str) -> None:
    print(f"[gcoresfm-relay] {message}", file=sys.stderr, flush=True)


def _fetch(url: str, timeout: float = HTTP_TIMEOUT) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/vnd.apple.mpegurl, */*",
        },
    )
    last_error: Optional[BaseException] = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = getattr(response, "status", 200)
                if status >= 400:
                    raise RelayError(f"HTTP {status} for {url}")
                return response.read()
        except urllib.error.HTTPError as exc:
            raise RelayError(f"HTTP {exc.code} for {url}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(0.6)
    raise RelayError(f"could not fetch {url}: {last_error}")


def parse_published(value: str) -> float:
    """Convert a Gcores ISO-8601 timestamp to Unix seconds."""
    if not isinstance(value, str) or not value.strip():
        raise RelayError("radio edition has no published-at timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RelayError(f"invalid published-at timestamp: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def parse_media_playlist(text: str, base_url: str) -> List[Segment]:
    """Read a media HLS playlist, preserving durations and resolving segment URLs."""
    segments: List[Segment] = []
    pending: Optional[float] = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            value = line[len("#EXTINF:"):].split(",", 1)[0].strip()
            try:
                pending = float(value)
            except ValueError as exc:
                raise RelayError(f"invalid EXTINF value {value!r}") from exc
        elif line and not line.startswith("#"):
            if pending is None:
                raise RelayError("segment without an EXTINF duration")
            segments.append(Segment(pending, urllib.parse.urljoin(base_url, line)))
            pending = None
    if not segments:
        raise RelayError("Gcores HLS playlist has no media segments")
    return segments


def resolve_latest_edition() -> Edition:
    """Resolve the newest Gcores is-fm edition, its media metadata and HLS segments."""
    listing_url = (
        f"{API_BASE}/radios?filter%5Bis-fm%5D=1"
        "&limit=1&sort=-published-at"
    )
    listing = json.loads(_fetch(listing_url))
    items = listing.get("data", [])
    if not items:
        raise RelayError("Gcores returned no is-fm editions")

    def published_key(item: dict) -> float:
        try:
            return parse_published(item.get("attributes", {}).get("published-at", ""))
        except RelayError:
            return 0.0

    newest = max(items, key=published_key)
    edition_id = str(newest.get("id", ""))
    if not edition_id:
        raise RelayError("newest is-fm edition has no id")

    detail_url = f"{API_BASE}/radios/{urllib.parse.quote(edition_id)}?include=media.timelines"
    detail = json.loads(_fetch(detail_url))
    data = detail.get("data", {})
    attributes = data.get("attributes", {})
    published_at = attributes.get("published-at", "")
    published_epoch = parse_published(published_at)
    title = attributes.get("title") or f"Gcores FM {edition_id}"

    media_items = [
        item for item in detail.get("included", [])
        if item.get("type") == "medias"
    ]
    if not media_items:
        raise RelayError(f"edition {edition_id} has no media object")
    media = media_items[0].get("attributes", {})
    hls_url = media.get("audio")
    if not isinstance(hls_url, str) or not hls_url:
        raise RelayError(f"edition {edition_id} has no audio URL")
    manifest_bytes = _fetch(hls_url)
    manifest_text = manifest_bytes.decode("utf-8", errors="replace")
    segments = parse_media_playlist(manifest_text, hls_url)

    return Edition(
        id=edition_id,
        title=title,
        published_at=published_at,
        published_epoch=published_epoch,
        hls_url=hls_url,
        segments=segments,
        fetched_at=time.time(),
    )


def edition_to_dict(edition: Edition) -> dict:
    return {
        "format": 1,
        "id": edition.id,
        "title": edition.title,
        "published_at": edition.published_at,
        "published_epoch": edition.published_epoch,
        "hls_url": edition.hls_url,
        "fetched_at": edition.fetched_at,
        "segments": [
            {"duration": segment.duration, "url": segment.url}
            for segment in edition.segments
        ],
    }


def edition_from_dict(data: dict) -> Edition:
    try:
        segments = [
            Segment(float(item["duration"]), str(item["url"]))
            for item in data["segments"]
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid cached HLS segment list") from exc
    if not segments:
        raise ValueError("cached HLS segment list is empty")
    try:
        published_at = str(data["published_at"])
        published_epoch = float(data["published_epoch"])
        hls_url = str(data.get("hls_url", ""))
        fetched_at = float(data.get("fetched_at", time.time()))
        edition_id = str(data["id"])
        title = str(data.get("title") or f"Gcores FM {edition_id}")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid cached edition metadata") from exc
    return Edition(
        id=edition_id,
        title=title,
        published_at=published_at,
        published_epoch=published_epoch,
        hls_url=hls_url,
        segments=segments,
        fetched_at=fetched_at,
    )


class LiveCatalog:
    """Cache the resolved edition and HLS segment list, retaining the last good copy.

    A last-good edition can also be loaded from a JSON file. When a cached
    edition exists, an expired TTL refreshes it in a background thread: station
    selection never waits for a slow Gcores API before receiving a playlist.
    The initial resolve (no cache at all) remains synchronous.
    """

    def __init__(
        self,
        ttl: float = CACHE_SECONDS,
        now: Callable[[], float] = time.time,
        resolver: Callable[[], Edition] = resolve_latest_edition,
        cache_path: Optional[Path] = None,
        refresh_in_background: bool = True,
        retry_after: float = RETRY_SECONDS,
    ) -> None:
        self._ttl = ttl
        self._now = now
        self._resolver = resolver
        self._cache_path = cache_path
        self._refresh_in_background = refresh_in_background
        self._retry_after = retry_after
        self._lock = threading.Lock()
        self._edition: Optional[Edition] = self._load_cache()
        self._expires = 0.0
        self._refreshing = False

    def _load_cache(self) -> Optional[Edition]:
        if self._cache_path is None:
            return None
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            edition = edition_from_dict(data)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            _log(f"no usable cached Gcores FM edition at {self._cache_path}: {exc}")
            return None
        _log(f"loaded cached Gcores FM edition {edition.id}: {edition.title}")
        return edition

    def _save_cache(self, edition: Edition) -> None:
        if self._cache_path is None:
            return
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._cache_path.with_name(self._cache_path.name + ".tmp")
            temporary.write_text(
                json.dumps(edition_to_dict(edition), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, self._cache_path)
        except OSError as exc:
            _log(f"could not write edition cache {self._cache_path}: {exc}")

    def _apply_locked(self, edition: Edition, now: float) -> Optional[Edition]:
        old = self._edition
        self._edition = edition
        self._expires = now + self._ttl
        self._refreshing = False
        return old

    def _announce(self, old: Optional[Edition], edition: Edition) -> None:
        if old is None or old.id != edition.id:
            _log(f"using Gcores FM edition {edition.id}: {edition.title}")

    def _refresh_worker(self) -> None:
        try:
            edition = self._resolver()
        except Exception as exc:
            with self._lock:
                self._refreshing = False
                self._expires = self._now() + self._retry_after
                cached = self._edition
            if cached is not None:
                _log(f"Gcores refresh failed, using cached edition {cached.id}: {exc}")
            else:
                _log(f"Gcores refresh failed: {exc}")
            return
        with self._lock:
            old = self._apply_locked(edition, self._now())
        self._announce(old, edition)
        self._save_cache(edition)

    def _start_refresh_locked(self) -> threading.Thread:
        self._refreshing = True
        thread = threading.Thread(
            target=self._refresh_worker, name="gcoresfm-refresh", daemon=True
        )
        thread.start()
        return thread

    def warm(self) -> None:
        """Refresh a stale cached edition without making an HTTP client wait."""
        if not self._refresh_in_background:
            return
        with self._lock:
            if self._edition is None or self._refreshing:
                return
            if self._now() < self._expires:
                return
            self._start_refresh_locked()

    def get(self) -> Edition:
        with self._lock:
            now = self._now()
            if self._edition is not None and now < self._expires:
                return self._edition
            if self._edition is not None and self._refresh_in_background:
                if not self._refreshing:
                    self._start_refresh_locked()
                return self._edition
            try:
                edition = self._resolver()
            except Exception as exc:
                if self._edition is not None:
                    self._expires = now + self._ttl
                    cached = self._edition
                    _log(f"Gcores refresh failed, using cached edition {cached.id}: {exc}")
                    return cached
                raise RelayError(f"could not resolve Gcores FM: {exc}") from exc
            old = self._apply_locked(edition, now)
        self._announce(old, edition)
        self._save_cache(edition)
        return edition


def edition_position(edition: Edition, now: float) -> float:
    """Return Gcores' wall-clock position in seconds within the edition."""
    total = edition.duration
    if total <= 0:
        raise RelayError("edition has no HLS duration")
    if now < edition.published_epoch:
        return 0.0
    return (now - edition.published_epoch) % total


def build_live_playlist(edition: Edition, now: Optional[float] = None) -> str:
    """Build an HLS media playlist starting at Gcores' current position.

    The returned playlist starts with the segment containing the computed live
    position, continues to the end of the edition, wraps to the first segment
    and plays through to the segment before the starting one once. This is one
    complete loop of the finite edition and mirrors the site's media-end loop.
    """
    total = edition.duration
    if total <= 0:
        raise RelayError("edition has no HLS duration")
    position = edition_position(edition, time.time() if now is None else now)

    cumulative = 0.0
    start_index = len(edition.segments) - 1
    for index, segment in enumerate(edition.segments):
        if position < cumulative + segment.duration:
            start_index = index
            break
        cumulative += segment.duration

    count = len(edition.segments)
    order = list(range(start_index, count)) + list(range(0, start_index))
    wrap_after = count - start_index
    target_duration = max(1, int(math.ceil(max(s.duration for s in edition.segments))))

    lines = [
        "#EXTM3U",
        "#EXT-X-VERSION:3",
        f"#EXT-X-TARGETDURATION:{target_duration}",
        "#EXT-X-MEDIA-SEQUENCE:0",
    ]
    for position_in_output, index in enumerate(order):
        if start_index > 0 and position_in_output == wrap_after:
            lines.append("#EXT-X-DISCONTINUITY")
        segment = edition.segments[index]
        lines.append(f"#EXTINF:{segment.duration:.6f},")
        lines.append(segment.url)
    lines.append("#EXT-X-ENDLIST")
    return "\n".join(lines) + "\n"


class RelayHandler(BaseHTTPRequestHandler):
    server_version = "GCoresFMRelay/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        _log(fmt % args)

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path
        if path == "/health":
            self._send(200, "text/plain; charset=utf-8", b"ok\n")
            return
        if path == "/live.m3u8":
            try:
                edition = self.server.catalog.get()
                body = build_live_playlist(edition).encode("utf-8")
            except Exception as exc:
                _log(f"live playlist error: {exc}")
                self._send(503, "text/plain; charset=utf-8", b"stream unavailable\n")
                return
            self._send(200, "application/vnd.apple.mpegurl", body)
            return
        self._send(404, "text/plain; charset=utf-8", b"not found\n")


def make_server(host: str, port: int, catalog: Optional[LiveCatalog] = None) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), RelayHandler)
    server.daemon_threads = True
    server.catalog = catalog or LiveCatalog()
    return server


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Local GCoresFM live HLS relay")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    catalog = LiveCatalog(cache_path=DEFAULT_CACHE_PATH)
    try:
        server = make_server(args.host, args.port, catalog)
    except OSError as exc:
        _log(f"cannot listen on {args.host}:{args.port}: {exc}")
        return 1
    try:
        _log(f"listening on http://{args.host}:{args.port}/live.m3u8")
        catalog.warm()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
