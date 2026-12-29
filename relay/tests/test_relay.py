# Copyright (C) 2026 ThomasTZh
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import relay


def make_edition(now: float = 1000.0) -> relay.Edition:
    segments = [
        relay.Segment(10.0, "https://example.test/seg-1.ts"),
        relay.Segment(10.0, "https://example.test/seg-2.ts"),
        relay.Segment(10.0, "https://example.test/seg-3.ts"),
    ]
    return relay.Edition(
        id="test-edition",
        title="Test FM",
        published_at="1970-01-01T00:16:40+00:00",
        published_epoch=now,
        hls_url="https://example.test/index.m3u8",
        segments=segments,
        fetched_at=now,
    )


class PlaylistTests(unittest.TestCase):
    def test_parse_relative_segments_and_timestamps(self) -> None:
        manifest = "\n".join(
            [
                "#EXTM3U",
                "#EXT-X-TARGETDURATION:20",
                "#EXTINF:12.5,",
                "a.ts",
                "#EXTINF:7.5,",
                "https://cdn.example.test/b.ts",
                "#EXT-X-ENDLIST",
            ]
        )
        segments = relay.parse_media_playlist(manifest, "https://cdn.example.test/dir/index.m3u8")
        self.assertEqual(
            segments,
            [
                relay.Segment(12.5, "https://cdn.example.test/dir/a.ts"),
                relay.Segment(7.5, "https://cdn.example.test/b.ts"),
            ],
        )
        self.assertAlmostEqual(
            relay.parse_published("2026-12-15T00:00:00.000+08:00"),
            1797264000.0,
            places=0,
        )
        self.assertAlmostEqual(relay.parse_published("1970-01-01T00:00:10Z"), 10.0)

    def test_live_position_uses_publication_clock_and_wraps(self) -> None:
        edition = make_edition(now=1000.0)
        self.assertEqual(relay.edition_position(edition, 900.0), 0.0)
        self.assertEqual(relay.edition_position(edition, 1012.0), 12.0)
        self.assertEqual(relay.edition_position(edition, 1031.0), 1.0)

    def test_playlist_starts_at_current_segment_and_wraps(self) -> None:
        edition = make_edition(now=1000.0)
        lines = relay.build_live_playlist(edition, 1025.0).splitlines()
        uris = [line for line in lines if not line.startswith("#")]
        self.assertEqual(
            uris,
            [
                "https://example.test/seg-3.ts",
                "https://example.test/seg-1.ts",
                "https://example.test/seg-2.ts",
            ],
        )
        discontinuity = lines.index("#EXT-X-DISCONTINUITY")
        self.assertEqual(lines[discontinuity - 1], "https://example.test/seg-3.ts")
        self.assertEqual(lines[discontinuity + 1], "#EXTINF:10.000000,")
        self.assertLess(discontinuity, lines.index(uris[1]))
        self.assertEqual(lines[-1], "#EXT-X-ENDLIST")
        self.assertEqual(lines.count("#EXT-X-DISCONTINUITY"), 1)

    def test_playlist_without_wrap_has_no_discontinuity(self) -> None:
        edition = make_edition(now=1000.0)
        lines = relay.build_live_playlist(edition, 1031.0).splitlines()
        uris = [line for line in lines if not line.startswith("#")]
        self.assertEqual(uris[0], "https://example.test/seg-1.ts")
        self.assertNotIn("#EXT-X-DISCONTINUITY", lines)
        self.assertEqual(uris[-1], "https://example.test/seg-3.ts")

    def test_catalog_caches_and_keeps_last_good_edition(self) -> None:
        clock = [1000.0]
        calls = []
        first = make_edition(1000.0)

        def resolver() -> relay.Edition:
            calls.append(clock[0])
            if len(calls) == 1:
                return first
            return relay.Edition(**{**first.__dict__, "id": "second-edition"})

        catalog = relay.LiveCatalog(
            ttl=60.0,
            now=lambda: clock[0],
            resolver=resolver,
            refresh_in_background=False,
        )
        self.assertEqual(catalog.get().id, "test-edition")
        self.assertEqual(catalog.get().id, "test-edition")
        self.assertEqual(len(calls), 1)

        clock[0] = 1061.0
        catalog._resolver = lambda: (_ for _ in ()).throw(relay.RelayError("offline"))
        self.assertEqual(catalog.get().id, "test-edition")

        catalog._resolver = resolver
        clock[0] = 2000.0
        self.assertEqual(catalog.get().id, "second-edition")

    def test_edition_cache_round_trip_and_fallback(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "latest-edition.json"
            edition = make_edition(now=1000.0)
            cache.write_text(
                json.dumps(relay.edition_to_dict(edition)),
                encoding="utf-8",
            )
            catalog = relay.LiveCatalog(
                now=lambda: 1000.0,
                resolver=lambda: (_ for _ in ()).throw(relay.RelayError("offline")),
                cache_path=cache,
                refresh_in_background=False,
            )
            self.assertEqual(catalog.get().id, "test-edition")
            self.assertTrue(cache.is_file())

    def test_cached_edition_refreshes_without_blocking_requests(self) -> None:
        import tempfile
        import time as time_module

        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "latest-edition.json"
            first = make_edition(now=1000.0)
            cache.write_text(
                json.dumps(relay.edition_to_dict(first)),
                encoding="utf-8",
            )
            gate = threading.Event()

            def slow_resolver() -> relay.Edition:
                gate.wait(timeout=2.0)
                return relay.Edition(**{**first.__dict__, "id": "fresh-edition"})

            catalog = relay.LiveCatalog(
                ttl=60.0,
                now=lambda: 2000.0,
                resolver=slow_resolver,
                cache_path=cache,
                refresh_in_background=True,
            )
            started = time_module.monotonic()
            edition = catalog.get()
            elapsed = time_module.monotonic() - started
            self.assertEqual(edition.id, "test-edition")
            self.assertLess(elapsed, 1.0)
            gate.set()
            deadline = time_module.monotonic() + 2.0
            while time_module.monotonic() < deadline:
                if catalog.get().id == "fresh-edition":
                    break
                time_module.sleep(0.02)
            self.assertEqual(catalog.get().id, "fresh-edition")


class HandlerTests(unittest.TestCase):
    def test_serves_only_health_and_live_playlist(self) -> None:
        edition = make_edition(now=1000.0)

        class Catalog:
            def get(self):
                return edition

        server = relay.make_server("127.0.0.1", 0, catalog=Catalog())
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=2
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"ok\n")
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/live.m3u8", timeout=2
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(
                    "application/vnd.apple.mpegurl",
                    response.headers.get("Content-Type", ""),
                )
                body = response.read().decode("utf-8")
                self.assertTrue(body.startswith("#EXTM3U\n"))
                self.assertIn("#EXT-X-ENDLIST", body)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/nope", timeout=2)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
