#!/usr/bin/env python3
"""Offline tests for transcribe.py, recheck.py and the publish step of run_episode.py (no model, no audio, no network).
Run:  python3 scripts/python/tests/test_transcribe.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish
import recheck
import run_episode
import transcribe as T


def seg(start, text, step=0.4, prob=0.95, lp=-0.2):
    words = [{"word": " " + w, "start": start + i * step, "end": start + (i + 1) * step, "probability": prob} for i, w in enumerate(text.split())]
    return {"start": start, "end": words[-1]["end"], "text": " " + text, "words": words, "avg_logprob": lp, "compression_ratio": 1.4}


def texts(segs):
    return [s["text"].strip() for s in segs]


def test_recover():
    first = [seg(100, "Here is the music."), seg(140, "Thank you."), seg(200, "because it's not worth it."), seg(210, "Thank you."), seg(212, "Bye.")]
    asked = []

    def listen(start, end):
        asked.append((start, end))
        return [seg(0.5, "the music."), seg(20, "You have failed", lp=-1.65, prob=0.1), seg(30, "Thank you."), seg(40, "Cue the theme", prob=0.2),
                seg(60, "Avoid the power-ups"), seg(99.5, "because it's not")]

    out, rep = recheck.recover(first, listen)
    assert texts(out) == ["Here is the music.", "Avoid the power-ups", "because it's not worth it.", "Thank you.", "Bye."], texts(out)
    assert len(asked) == 1 and abs(asked[0][0] - 99.6) < 0.01
    assert rep["dropped"] == 1 and rep["recovered"][0][2] == 3 and rep["empty"] == []
    # nothing clear is heard: nothing is added, and the stretch is reported
    out, rep = recheck.recover(first, lambda *a: [seg(20, ". . ."), seg(30, "We'll be right back.")])
    assert len(out) == 4 and len(rep["empty"]) == 1
    # the theme song and ordinary pauses are not listened to again, and a real 'Thank you.' in conversation stays
    calm = [seg(1, "Tagline here."), seg(22, "And welcome."), seg(60 - 36, "Thank you."), seg(30, "So, the game.")]
    out, rep = recheck.recover(calm, lambda *a: 1 / 0)
    assert texts(out) == texts(calm)


def test_repeats_and_punctuation():
    first = [seg(100, "We send him out on a boat."), seg(160, "Next subject.")]
    out, _ = recheck.recover(first, lambda *a: [seg(20, "send him out on a boat"), seg(24, "Got it.")])
    assert texts(out) == texts(first)  # the timing slipped; it was already there
    ragged, tidy = " ".join(["word"] * 49 + ["end"]), " ".join(["word"] * 24 + ["stop."] + ["word"] * 24 + ["end."])
    for second, want in ((tidy, tidy), ("Too short.", ragged)):
        out, _ = recheck.recover([seg(100, "Before."), seg(160, "After.")], lambda s, e: [seg(125 - s, ragged if s < 101 else second)])
        assert texts(out)[1] == want


def test_hole_inside_a_segment():
    s = seg(100, "one two three four")
    for w in s["words"][2:]:
        w["start"] += 50
        w["end"] += 50
    out, _ = recheck.recover([s], lambda *a: [seg(20, "in between")])
    assert texts(out) == ["one two", "in between", "three four"]


def test_sentences():
    far = T.sentences([seg(10, "Yeah.", step=0.3), seg(50, "Something else entirely.")])
    assert [round(c["start"]) for c in far] == [10, 50]  # not one 40-second subtitle
    near = T.sentences([seg(10, "Yeah.", step=0.3), seg(11, "Something else entirely.")])
    assert len(near) == 1


def test_names_and_prompt():
    assert T.prompt_for("131 - Seicross").endswith("the NES game Seicross.") and T.prompt_for("") == T.DEFAULT_PROMPT
    assert "game 1943." in T.prompt_for("122 - 1943")
    assert T.fix_names("And welcome to Nostalgia, at nostalgiacast.com") == "And welcome to NEStalgia, at NEStalgiaCast.com"
    assert T.fix_names("welcome to NostalgiaCast") == "welcome to NEStalgiaCast"
    assert T.fix_names("pure nostalgia for me") == "pure nostalgia for me"


def test_publish():
    """An upload still works when GitHub has moved on, and only the tool's own files go up."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        def git(where, *args):
            return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout

        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(td / "hub")], check=True)
        for name in ("mac", "bot"):
            subprocess.run(["git", "clone", "-q", str(td / "hub"), str(td / name)], check=True, capture_output=True)
            git(td / name, "config", "user.name", "t")
            git(td / name, "config", "user.email", "t@example.com")
            git(td / name, "checkout", "-q", "-B", "main")
        mac, bot = td / "mac", td / "bot"
        (mac / "transcripts").mkdir()
        (mac / "transcripts/001-a.md").write_text("a\n")
        (mac / "scripts/python").mkdir(parents=True)
        source = Path(publish.__file__).read_text()
        (mac / "scripts/python/publish.py").write_text(source.replace("return 0 if a.no_wait", "return 0 if True"))
        git(mac, "add", ".")
        git(mac, "commit", "-qm", "start")
        git(mac, "push", "-q", "origin", "main")
        git(bot, "pull", "-q", "origin", "main")
        (bot / "auto.txt").write_text("x")
        git(bot, "add", ".")
        git(bot, "commit", "-qm", "Auto-update")
        git(bot, "push", "-q", "origin", "main")

        (mac / "transcripts/002-b.md").write_text("b\n")
        (mac / "draft.txt").write_text("not finished")
        run_episode.REPO = mac
        assert run_episode.publish("002")
        up = git(td / "hub", "ls-tree", "-r", "--name-only", "main").split()
        assert "transcripts/002-b.md" in up and "auto.txt" in up and "draft.txt" not in up


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
