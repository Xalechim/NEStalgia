#!/usr/bin/env python3
"""Transcribe a NEStalgia episode.

Pipeline: ffmpeg -> 16 kHz mono wav -> find the talking (Silero, which comes with faster-whisper) -> mlx-whisper (Apple Silicon) on each
stretch of talking by itself, for text and timestamps -> sentences -> paragraphs at natural thought breaks (see paragraphs.py)
-> .md (a timestamp on every paragraph) and .vtt (sentence-level subtitles).
There are no speaker labels: they were tried and weren't reliable enough to publish.

Usage:
  transcribe.py AUDIO --out transcripts/446-touchdown-fever [--title "446 - Touchdown Fever"] [--prompt-file FILE]
                [--cache-dir DIR]

Setup is described in scripts/README.md.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paragraphs  # noqa: E402

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
DEFAULT_PROMPT = (
    "Glossary: NEStalgia, {game}Famicom, Konami, Capcom, Hudson Soft, Tecmo, Zapper, Power Pad, "
    "Mike, Sean, Joe, Sam."
)
RATE = 16000        # samples per second Whisper works with
LONGEST = 28        # seconds of talking to give Whisper at once; it hears 30 at a time
SHORTER = 12        # ... and when that went wrong, in pieces of this size
SPARSE = 1.2        # fewer words a second than this means Whisper skipped some
PAUSE = 3           # a silence of this many seconds always starts a new stretch
MIN_SENTENCE = 0.8  # seconds; shorter sentences are merged into the next one
MERGE_GAP = 5.0     # ... unless the next one is this many seconds away


def prompt_for(title: str) -> str:
    """The glossary plus the episode's game, so 'Seicross' isn't heard as 'Sigh Cross'. title: '131 - Seicross'."""
    game = re.sub(r"^\d+\s*-\s*", "", title).strip()
    return DEFAULT_PROMPT.replace("{game}", f"{game}, " if game else "")


def to_wav(src: str, dst: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", dst], check=True)


def group_speech(found, rate=RATE, longest=LONGEST):
    """[{'start', 'end'}] in samples -> [(start, end)]: neighbours joined into stretches Whisper can hear in one go."""
    out = []
    for s in found:
        if out and s["end"] - out[-1][0] <= longest * rate and s["start"] - out[-1][1] < PAUSE * rate:
            out[-1] = (out[-1][0], s["end"])
        else:
            out.append((s["start"], s["end"]))
    return out


def find_speech(audio, longest=LONGEST):
    """Where the talking is. Music and silence are left out, because over those Whisper skips talk or makes up lines."""
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
    except ImportError:
        sys.exit("The speech finder isn't installed yet. Run this once in Terminal, then try again:\n"
                 "  ~/.venvs/nestalgia/bin/python -m pip install faster-whisper")
    return group_speech(get_speech_timestamps(audio, VadOptions(max_speech_duration_s=longest, min_silence_duration_ms=160, speech_pad_ms=200)), longest=longest)


def listen(wav: str, prompt: str) -> dict:
    """Whisper on one stretch of talking at a time. Every stretch starts fresh with the prompt, so a slip can't carry on into the rest of
    the episode, which is what happened when Whisper was given the whole episode at once."""
    import mlx_whisper
    import numpy as np

    with wave.open(wav) as f:
        audio = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    def hear(a, b):
        found = mlx_whisper.transcribe(audio[a:b], path_or_hf_repo=WHISPER_MODEL, language="en", initial_prompt=prompt, word_timestamps=True,
                                       condition_on_previous_text=False, verbose=None)["segments"]
        return [shifted(s, a / RATE) for s in found]

    segments = []
    for a, b in find_speech(audio):
        heard = hear(a, b)
        if stumbled(heard, (b - a) / RATE):
            again = [s for x, y in find_speech(audio[a:b], SHORTER) for s in hear(a + x, a + y)]
            if not looping(again) and (looping(heard) or count_words(again) > count_words(heard)):
                heard = again
        for x, y in skipped(heard, a / RATE, b / RATE):
            heard = split(heard, x) + [s for s in hear(int(x * RATE), int(y * RATE)) if len(s["text"].split()) >= 4 and not looping([s])]  # short or stuck ones are made up
        segments += sorted(heard, key=lambda s: s["start"])
    return {"segments": segments}


def skipped(segs, start, end):
    """[(from, to)] of the parts of a stretch that have no words. It has no silence that long, so there Whisper skipped some talk."""
    words = sorted((w for s in segs for w in s.get("words") or []), key=lambda w: w["start"])
    ends = [start] + [min(w["end"], w["start"] + 1) for w in words]  # Whisper can draw a word out over what it skipped
    return [(x, y) for x, y in zip(ends, [w["start"] for w in words] + [end]) if y - x >= PAUSE] if words else []


def split(segs, at):
    """Cut the segment that runs across this moment in two, so what is found there goes in between."""
    out = []
    for s in segs:
        words = s.get("words") or []
        for part in ([w for w in words if w["start"] < at], [w for w in words if w["start"] >= at]) if words else ():
            if part:
                part[-1] = {**part[-1], "end": min(part[-1]["end"], at)} if part[-1]["start"] < at else part[-1]
                out.append({**s, "start": part[0]["start"], "end": part[-1]["end"], "text": "".join(w["word"] for w in part), "words": part})
    return out


def count_words(segs):
    return sum(len(s["text"].split()) for s in segs)


def looping(segs):
    """The same few words six times in a row or more ("up and up and up and ...")."""
    return bool(re.search(r"\b(\w[^.?!]{0,30}?)(?:\W+\1\b){5,}", " ".join(s["text"] for s in segs), re.I))


def stumbled(segs, seconds):
    """Did Whisper get stuck, or write far fewer words than people say in that time (about 3 a second)?"""
    spans = [(count_words(segs), seconds)] + [(count_words([s]), s["end"] - s["start"]) for s in segs]
    return looping(segs) or any(length >= 8 and n < SPARSE * length for n, length in spans)


def shifted(seg, by):
    """A segment with its times moved from the stretch's clock to the episode's."""
    words = [{**w, "start": w["start"] + by, "end": w["end"] + by} for w in seg.get("words") or []]
    return {**seg, "start": seg["start"] + by, "end": seg["end"] + by, "words": words}


def runaway(text: str) -> bool:
    """Whisper sometimes loops on music/laughter ("Ha! Ha! Ha! ..."). Talk with a short run in it ("or 2, 2, 2, 2, 2") is not that."""
    toks = [t.strip(".,!?").lower() for t in text.split()]
    run = 1
    for x, y in zip(toks, toks[1:]):
        run = run + 1 if x == y else 1
        if run >= 5 and run >= len(toks) / 2:
            return True
    return False


def clean_segments(segments):
    """Drop empty, looping, and immediately repeated segments."""
    out, prev = [], None
    for s in segments:
        txt = s["text"].strip()
        if not re.search(r"[A-Za-z0-9]", txt) or runaway(txt) or (txt == prev and s["end"] - s["start"] < 2.0):
            continue
        out.append(s)
        prev = txt
    return out


def sentences(segs, min_dur=MIN_SENTENCE):
    """Split Whisper segments into sentences using word timestamps. Returns [{'start','end','text'}]."""
    sents = []
    for s in segs:
        words = s.get("words") or [{"word": " " + s["text"].strip(), "start": s["start"], "end": s["end"]}]
        cur = []
        for w in words:
            cur.append(w)
            if w["word"].strip()[-1:] in ".?!":
                sents.append(cur)
                cur = []
        if cur:
            sents.append(cur)
    merged, carry = [], []
    for sent in sents:  # merge sentences shorter than min_dur into the next one
        sent = carry + sent
        if carry and sent[len(carry)]["start"] - carry[-1]["end"] >= MERGE_GAP:  # too far apart to be one subtitle
            merged.append(carry)
            sent = sent[len(carry):]
        if sent[-1]["end"] - sent[0]["start"] < min_dur:
            carry = sent
        else:
            merged.append(sent)
            carry = []
    if carry:
        if merged:
            merged[-1] += carry
        else:
            merged.append(carry)
    return [{"start": m[0]["start"], "end": m[-1]["end"], "text": "".join(w["word"] for w in m).strip()} for m in merged]


def fix_names(text: str) -> str:
    """Whisper hears the show's name as Nostalgia/Nastalgia, and the site's as NostalgiaCast. 'Nostalgia' by itself is left alone:
    it is often just the word."""
    text = re.sub(r"welcome to (?:Nostalgia|Nastalgia|Nestalgia)\b(?!cast)", "welcome to NEStalgia", text)
    return re.sub(r"\bn[aeo]st[ae]lg(?:ia|y|a|i)cast", "NEStalgiaCast", text, flags=re.I)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--out", required=True, help="output path without extension")
    ap.add_argument("--title", default="")
    ap.add_argument("--prompt-file")
    ap.add_argument("--cache-dir", help="reuse/save the raw Whisper result here")
    a = ap.parse_args()

    prompt = Path(a.prompt_file).read_text().strip() if a.prompt_file else prompt_for(a.title)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cache = Path(a.cache_dir) / (out.name + ".whisper.json") if a.cache_dir else None

    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        to_wav(a.audio, wav)
        if cache and cache.exists():
            res = json.loads(cache.read_text())
        else:
            res = listen(wav, prompt)
            if cache:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(res, default=float))
        segments = clean_segments(res["segments"])

    cues = sentences(segments)
    for c in cues:
        c["text"] = fix_names(c["text"])
    paras = paragraphs.group(cues)
    out.with_suffix(".md").write_text(paragraphs.to_markdown(a.title, paras))
    out.with_suffix(".vtt").write_text(paragraphs.to_vtt(cues))
    minutes = (cues[-1]["end"] / 60) if cues else 0
    print(f"{out.name}: {len(cues)} sentences, {len(paras)} paragraphs, {minutes:.1f} min")


if __name__ == "__main__":
    sys.exit(main())
