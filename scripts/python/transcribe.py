#!/usr/bin/env python3
"""Transcribe a NEStalgia episode.

Pipeline: ffmpeg -> 16 kHz mono wav -> mlx-whisper (Apple Silicon) for text and timestamps -> a
second listen to stretches that went wrong (see drift.py) and to long ones with no words (recheck.py) -> sentences -> paragraphs at
natural thought breaks (see paragraphs.py) -> .md (a timestamp on every paragraph) and .vtt (sentence-level subtitles).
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import drift  # noqa: E402
import paragraphs  # noqa: E402
import recheck  # noqa: E402

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
DEFAULT_PROMPT = (
    "Glossary: NEStalgia, Famicom, Konami, Capcom, Hudson Soft, Tecmo, Zapper, Power Pad, "
    "Mike, Sean, Joe, Sam."
)
MIN_SENTENCE = 0.8  # seconds; shorter sentences are merged into the next one
MERGE_GAP = 5.0     # ... unless the next one is this many seconds away


def prompt_for(title: str) -> str:
    """The glossary plus the episode's game, so 'Seicross' isn't heard as 'Sigh Cross'. title: '131 - Seicross'."""
    game = re.sub(r"^\d+\s*-\s*", "", title).strip()
    return f"{DEFAULT_PROMPT} This episode is about the NES game {game}." if game else DEFAULT_PROMPT


def to_wav(src: str, dst: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", dst], check=True)


def listen(wav: str, prompt: str) -> dict:
    import mlx_whisper

    return mlx_whisper.transcribe(
        wav,
        path_or_hf_repo=WHISPER_MODEL,
        initial_prompt=prompt,
        word_timestamps=True,
        condition_on_previous_text=True,  # keeps punctuation and capitalization consistent
        verbose=None,
    )


def listen_again(wav: str, prompt: str, segments):
    """Listen again to stretches that lost their punctuation or got stuck on a phrase (drift.py), then to the long holes (recheck.py).
    Never fails the transcript: if a step goes wrong, what there was before it is kept."""
    def part(start, end):
        clip = wav + ".part.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", wav, clip], check=True)
        return clean_segments(listen(clip, prompt)["segments"])

    ts = paragraphs.fmt_ts
    try:
        segments, report = drift.redo(segments, part)
        for a, b in report["fixed"]:
            print(f"   cleaned up {ts(a)}-{ts(b)} (it had lost its punctuation or was repeating itself)")
        for a, b in report["left"]:
            print(f"   still untidy: {ts(a)}-{ts(b)}  (little punctuation; worth a look)")
    except Exception as e:
        print(f"   couldn't clean up the untidy stretches ({type(e).__name__}: {e}); left them as they were")
    try:
        segments, report = recheck.recover(segments, part)
    except Exception as e:
        print(f"   couldn't listen again to the quiet stretches ({type(e).__name__}: {e}); kept the first pass")
        return segments
    for a, b, n in report["recovered"]:
        print(f"   recovered {n} missed words at {ts(a)}-{ts(b)}")
    if report["dropped"]:
        print(f"   removed {report['dropped']} doubtful line(s) beside the gaps (made up, or replaced by what was heard)")
    if report["empty"]:
        print("   nothing new heard in: " + ", ".join(f"{ts(a)}-{ts(b)}" for a, b in report["empty"]) + "  (usually music; have a listen if you expected talking)")
    return segments


def runaway(text: str) -> bool:
    """Whisper sometimes loops on music/laughter ("Ha! Ha! Ha! ...")."""
    toks = [t.strip(".,!?").lower() for t in text.split()]
    run = 1
    for x, y in zip(toks, toks[1:]):
        run = run + 1 if x == y else 1
        if run >= 5:
            return True
    return False


def clean_segments(segments):
    """Drop empty, looping, and immediately repeated segments."""
    out, prev = [], None
    for s in segments:
        txt = s["text"].strip()
        if not txt or runaway(txt) or (txt == prev and s["end"] - s["start"] < 2.0):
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
        segments = listen_again(wav, prompt, clean_segments(res["segments"]))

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
