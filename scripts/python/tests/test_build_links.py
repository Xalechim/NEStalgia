#!/usr/bin/env python3
"""Offline test: a bad links file costs one episode its Links tab, never the whole site build.
Run:  python3 scripts/python/tests/test_build_links.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_site as S

GOOD = {"items": [{"name": "Monopoly", "kind": "game", "timestamp": "01:30", "description": "A board game.",
                   "links": [{"url": "https://en.wikipedia.org/wiki/Monopoly", "source": "wikipedia"}]}]}


def main():
    with tempfile.TemporaryDirectory() as td:
        S.REPO = Path(td)
        folder = S.REPO / "data/links"
        folder.mkdir(parents=True)
        (folder / "461-good.json").write_text(json.dumps(GOOD))
        (folder / "462-cut-off.json").write_text(json.dumps(GOOD)[:60])
        no_time = json.loads(json.dumps(GOOD))
        del no_time["items"][0]["timestamp"]
        (folder / "463-no-timestamp.json").write_text(json.dumps(no_time))
        assert "Monopoly" in S.render_links(461) and 'data-t="90"' in S.render_links(461)
        assert S.render_links(462) == ""
        assert S.render_links(463) == ""
        assert S.render_links(464) == ""  # no file at all
    print("all tests passed")


if __name__ == "__main__":
    main()
