#!/usr/bin/env python3
"""Offline tests for transcribe.py and the publish step of run_episode.py (no model, no audio, no network).
Run:  python3 scripts/python/tests/test_transcribe.py"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish
import run_episode
import transcribe as T


def seg(start, text, step=0.4, prob=0.95, lp=-0.2):
    words = [{"word": " " + w, "start": start + i * step, "end": start + (i + 1) * step, "probability": prob} for i, w in enumerate(text.split())]
    return {"start": start, "end": words[-1]["end"], "text": " " + text, "words": words, "avg_logprob": lp, "compression_ratio": 1.4}


def texts(segs):
    return [s["text"].strip() for s in segs]


def test_listen():
    """Each stretch of talking is heard by itself, from a fresh start, and its times land on the episode's clock."""
    import types
    r = T.RATE
    found = [{"start": 0, "end": 10 * r}, {"start": 11 * r, "end": 20 * r}, {"start": 21 * r, "end": 40 * r}, {"start": 90 * r, "end": 95 * r}]
    assert T.group_speech(found) == [(0, 20 * r), (21 * r, 40 * r), (90 * r, 95 * r)]
    asked = []

    def transcribe(audio, **kw):
        asked.append((len(audio) // r, kw["condition_on_previous_text"], kw["initial_prompt"]))
        n = len(audio) // r
        if n == 19:  # the whole stretch gets stuck; in pieces it doesn't
            return {"segments": [seg(1, "up and " * 30)]}
        return {"segments": [seg(1, " ".join(f"word{i}" for i in range(int((n - 1) / 0.4))))]}

    real, T.find_speech = T.find_speech, lambda audio, longest=0: [(0, 9 * r), (9 * r, 19 * r)] if longest == T.SHORTER else T.group_speech(found)
    sys.modules["mlx_whisper"] = types.SimpleNamespace(transcribe=transcribe)
    try:
        with tempfile.TemporaryDirectory() as td:
            with wave.open(td + "/a.wav", "wb") as f:
                f.setparams((1, 2, r, 0, "NONE", ""))
                f.writeframes(bytes(2 * 100 * r))
            out = T.listen(td + "/a.wav", "Glossary.")["segments"]
    finally:
        T.find_speech = real
        del sys.modules["mlx_whisper"]
    assert asked == [(20, False, "Glossary."), (19, False, "Glossary."), (9, False, "Glossary."), (10, False, "Glossary."), (5, False, "Glossary.")], asked
    assert [s["start"] for s in out] == [1, 22, 31, 91] and out[3]["words"][0]["start"] == 91


def test_runaway():
    assert T.runaway("Ha! Ha! Ha! Ha! Ha! Ha!") and T.runaway("Oh ha ha ha ha ha ha")
    assert not T.runaway("The swings happen quicker. You're just doing 1, 2, 3, 4, or 2, 2, 2, 2, 2.")  # 396 lost two sentences to this


def test_skipped():
    """246 on the Mac: a sentence breaks off, and the rest of the stretch is missing."""
    s = [seg(100, "You might not make that connection right away because there's really no..."), seg(112, "I don't know.")]
    s[0]["words"][-1]["end"] = 111  # drawn out over the hole
    holes = T.skipped(s, 100, 120)
    assert [(round(a), round(b)) for a, b in holes] == [(105, 112), (113, 120)], holes
    both = [seg(100, "One two three four.")]
    both[0]["words"][2:] = seg(110, "three four.")["words"]
    assert texts(T.split(both, 101)) == ["One two", "three four."] and T.split(both, 101)[0]["end"] <= 101
    assert T.skipped(s[:1], 100, 106) == [] and T.skipped([], 0, 9) == []


def test_stumble():
    """Two stretches of 439 on the Mac: one stuck on "up and", one of 60 words written as 18."""
    good = [seg(0, "So I guess in a way the game is forcing you to be a little stealthy but it should have went more in on that " * 3)]
    assert not T.stumbled(good, 28) and not T.looping([seg(0, "No, no, no, no. It just goes up and up and up.")])
    assert T.stumbled([seg(0, "and had like a " + "up and " * 28 + "when you're near a chest, right?")], 14)
    assert T.stumbled([seg(0, "I don't know if you're a ninja, but you're not feeling like a ninja.", step=1.6)], 24)
    assert T.stumbled([], 20) and not T.stumbled([seg(0, "Yeah.")], 3)
    assert T.clean_segments([seg(0, "."), seg(9, "\u0432\u0441\u0442\u0440\u0435\u0447 \u0432\u0441\u0442\u0440\u0435\u0447")]) == []


def test_sentences():
    far = T.sentences([seg(10, "Yeah.", step=0.3), seg(50, "Something else entirely.")])
    assert [round(c["start"]) for c in far] == [10, 50]  # not one 40-second subtitle
    near = T.sentences([seg(10, "Yeah.", step=0.3), seg(11, "Something else entirely.")])
    assert len(near) == 1


def test_names_and_prompt():
    assert T.prompt_for("131 - Seicross").startswith("Glossary: NEStalgia, Seicross, Famicom") and "{" not in T.prompt_for("")
    assert " 1943, " in T.prompt_for("122 - 1943")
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
