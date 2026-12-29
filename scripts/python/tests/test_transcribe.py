#!/usr/bin/env python3
"""Offline tests for transcribe.py, recheck.py and the publish step of run_episode.py (no model, no audio, no network).
Run:  python3 scripts/python/tests/test_transcribe.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import drift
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
    first = [seg(100, "Here is the music from the first level."), seg(140, "Thank you."), seg(200, "because it's really just not worth it at all."), seg(210, "Thank you."), seg(212, "Bye.")]
    asked = []

    def listen(start, end):
        asked.append((start, end))
        return [seg(0.5, "first level."), seg(20, "You have failed", lp=-1.65, prob=0.1), seg(30, "Thank you."), seg(40, "Cue the theme", prob=0.2),
                seg(60, "Avoid the power-ups"), seg(101.8, "because it's really just")]

    out, rep = recheck.recover(first, listen)
    assert texts(out) == ["Here is the music from the first level.", "Avoid the power-ups", "because it's really just not worth it at all.", "Thank you.", "Bye."], texts(out)
    assert len(asked) == 1 and abs(asked[0][0] - 101.2) < 0.01
    assert rep["dropped"] == 1 and rep["recovered"][0][2] == 3 and rep["empty"] == []
    # nothing clear is heard: nothing is added, and the stretch is reported
    out, rep = recheck.recover(first, lambda *a: [seg(20, ". . ."), seg(30, "We'll be right back.")])
    assert len(out) == 4 and len(rep["empty"]) == 1
    # the theme song and ordinary pauses are not listened to again, and a real 'Thank you.' in conversation stays
    calm = [seg(1, "Tagline here."), seg(22, "And welcome to NEStalgia."), seg(60 - 36, "Thank you."), seg(30, "So, the game.")]
    out, rep = recheck.recover(calm, lambda *a: 1 / 0)
    assert texts(out) == texts(calm)


def test_made_up_lines():
    """What the Mac wrote for episode 450 at 24:41: made-up lines all through a music clip and the talk after it."""
    first = [seg(1481, "Just gotta listen to Kiss from a Rose."), seg(1495.8, "I'll see you next time. I'll see you next time.", step=0.27),
             seg(1507.6, "I'll see you next time.", step=1.1), seg(1525.4, "I don't know.", step=1), seg(1554.9, "I don't know.", step=1.5),
             seg(1576, "I don't know.", step=0.7), seg(1578.9, "Some give you different shooting modes, right?")]
    asked = []

    def listen(start, end):
        asked.append((start, end))
        return [seg(1550 - start, "There are power-ups in this game too, but I was reading a guide that said avoid them."),
                seg(1575 - start, "I don't really know what they did aside from")]

    out, _ = recheck.recover(first, listen)
    assert len(asked) == 1 and texts(out) == [texts(first)[0], *texts(listen(0, 0)), texts(first)[-1]], texts(out)
    # a short line that was clear is put back when nothing replaces it
    real = [seg(100, "So that is the whole level there."), seg(103, "No way."), seg(130, "Anyway, let's move on to the music.")]
    out, _ = recheck.recover(real, lambda *a: [])
    assert texts(out) == texts(real)


def test_repeats_and_punctuation():
    first = [seg(100, "So we send him out on a boat."), seg(160, "Then on to the next subject after that.")]
    out, _ = recheck.recover(first, lambda *a: [seg(20, "send him out on a boat"), seg(24, "Got it.")])
    assert texts(out) == texts(first)  # the timing slipped; it was already there
    ragged, tidy = " ".join(["word"] * 49 + ["end"]), " ".join(["word"] * 24 + ["stop."] + ["word"] * 24 + ["end."])
    for second, want in ((tidy, tidy), ("Too short.", ragged)):
        out, _ = recheck.recover([seg(97, "This is what was said before the music."), seg(160, "This is what was said after the music.")], lambda s, e: [seg(125 - s, ragged if s < 101 else second)])
        assert texts(out)[1] == want


def test_drift():
    def talk(start, n, tidy, step=0.4):
        """n different words from `start`; a full stop every 10 words if tidy."""
        return [seg(start + i * step, " ".join(f"w{int(start)}x{k}" + ("." if tidy and k % 10 == 9 else "") for k in range(i, min(i + 10, n))), step) for i in range(0, n, 10)]

    good, bad = talk(0, 100, True), talk(40, 1500, False)  # tidy for 40 s, then ten minutes without a full stop
    fresh = lambda lo, hi: [{**s, "start": s["start"] - lo, "end": s["end"] - lo, "words": [{**w, "start": w["start"] - lo, "end": w["end"] - lo} for w in s["words"]]}
                            for s in talk(40, 1500, True) if lo <= s["start"] + 2 <= hi]
    asked = []
    out, rep = drift.redo(good + bad, lambda lo, hi: asked.append((lo, hi)) or fresh(lo, hi))
    ws = drift.words_of(out)
    assert not rep["left"] and drift.badness(ws) == 0 and len(ws) >= 1560 and out[:10] == good
    assert all(hi - lo <= drift.PIECE * 1.25 for lo, hi in asked) and asked[0][0] >= 39
    # a new listen that is no better, or that lost talk, is not used
    assert texts(drift.redo(good + bad, lambda lo, hi: [])[0]) == texts(good + bad)
    # a stuck loop: replaced if the new listen is good, otherwise written once
    stuck = [seg(0, "It looks like"), seg(2, " ".join(["a platformer or"] * 20)), seg(40, "a puzzle game.")]
    out, _ = drift.redo(stuck, lambda lo, hi: [seg(0.1, "a platformer or a puzzle or a maze.")])
    assert "a maze." in " ".join(texts(out)) and " ".join(texts(out)).count("platformer") == 1, texts(out)
    out, _ = drift.redo(stuck, lambda lo, hi: [])
    assert " ".join(texts(out)).count("platformer") <= 2, texts(out)
    assert texts(drift.redo([seg(0, "No, no, no, no. Fine.")], lambda *a: 1 / 0)[0]) == ["No, no, no, no. Fine."]


def test_drift_keeps_talk():
    # a new piece is tidy and nearly as long, but skipped 16 seconds of talk: not used as it is
    old = [seg(i * 4, " ".join(f"o{i}x{k}" for k in range(10))) for i in range(60)]
    tidy = lambda lo, hi: [seg(i * 4 - lo, " ".join(f"o{i}x{k}" for k in range(9)) + " end.") for i in range(60) if lo <= i * 4 + 2 <= hi and not 30 <= i < 35]
    ws = drift.words_of(drift.redo(old, tidy)[0])
    assert all(any(w["word"].strip() == f"o{i}x0" for w in ws) for i in range(60))


def test_missing_welcome():
    """Episode 468: the theme's "Nostalgia!" was written over the welcome."""
    first = [seg(1, "Air superiority won't mean squat if you can't hack it.")] + [seg(s, "Nostaligia", step=2) for s in (6, 12, 15, 22, 27)] + \
            [seg(36, "Yeah, you know I'm the last one to ever miss an episode.")]
    out, _ = recheck.recover(first, lambda lo, hi: [seg(22 - lo, "And welcome to Nostalgia, I'm Mike and I'm Joe.")])
    assert texts(out) == [texts(first)[0], "And welcome to Nostalgia, I'm Mike and I'm Joe.", texts(first)[-1]], texts(out)


def test_goodbye():
    end = [seg(1000, "That is the end of the episode, everybody."), seg(1004, "Thank you."), seg(1005, "Bye."), seg(1040, "Thank you."), seg(1070, "Thank you.")]
    out, rep = recheck.recover(end, lambda *a: [])
    assert texts(out) == texts(end)[:3] and rep["dropped"] == 2  # the real goodbye stays, the ones over the closing music go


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


def test_redo_keeps_file_name():
    with tempfile.TemporaryDirectory() as td:
        run_episode.REPO = Path(td)
        (Path(td) / "episodes").mkdir()
        (Path(td) / "transcripts").mkdir()
        audio = Path("NES 433 - Conan.mp3")
        assert run_episode.episode_name(433, audio)[1] == "433-conan"
        (Path(td) / "episodes/433-conan-the-mysteries-of-time.md").write_text("x")
        assert run_episode.episode_name(433, audio)[1] == "433-conan-the-mysteries-of-time"
        (Path(td) / "transcripts/433-old-name.md").write_text("x")
        assert run_episode.episode_name(433, audio)[1] == "433-old-name"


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
