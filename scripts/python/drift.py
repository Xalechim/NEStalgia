"""Find where Whisper slipped into a bad habit, and listen again from there.

Whisper carries its own last words forward as a hint, which keeps the style consistent but also keeps mistakes going: after a stumble it
can write one endless lowercase run without punctuation, or the same phrase over and over, sometimes until the episode ends. A fresh
listen in shorter pieces breaks the habit. redo() listens again only to the bad stretches, a few minutes at a time, and swaps a piece in
only if it is better and just as complete.

Pure Python: the listening itself is a function passed in, so the tests run without a model.
"""
import re

from recheck import end_of, norm, start_of, words_of

RUN = 120          # this many words without a full stop is a bad stretch (tidy episodes stay under it)
REPEAT = 4         # a phrase said this many times in a row ...
REPEAT_WORDS = 12  # ... and this many words in all is a stuck loop ("no, no, no, no" is not)
PHRASE = 10        # longest phrase, in words, to look for loops of
JOIN = 60.0        # bad stretches this many seconds apart are redone as one
PIECE = 240.0      # seconds to listen to in one go
SMALLEST = 45.0    # don't split a piece that is still bad below this
COMPLETE = 0.9     # a new piece needs at least this share of the old one's words (loops counted once)


def loops(words):
    """[(first, last + 1, phrase length)] of stuck loops, as positions in the list of words."""
    t = [norm(w["word"]) for w in words]
    out, i = [], 0
    while i < len(t):
        best = None
        for n in range(1, PHRASE + 1):
            j = i + n
            while j < len(t) and t[j] == t[j - n]:
                j += 1
            if (j - i) // n >= REPEAT and j - i >= REPEAT_WORDS:
                best = (i, j, n)
                break
        if best:
            out.append(best)
            i = best[1]
        else:
            i += 1
    return out


def runs(words, most=RUN):
    """[(first, last + 1)] of stretches of more than `most` words without . ? or !"""
    out, i = [], 0
    for j, w in enumerate(words + [{"word": "."}]):
        if re.search(r"[.?!]['\"”’)]*$", w["word"].strip()):
            if j - i > most:
                out.append((i, min(j + 1, len(words))))
            i = j + 1
    return out


def badness(words):
    """How many words are inside bad stretches. A shorter run counts here than in finding them, so 'slightly bad' still loses to good."""
    return sum(b - a for a, b in runs(words, RUN // 2)) + sum(b - a for a, b, _ in loops(words))


def size(words):
    """How many words, with a stuck loop counted once."""
    return len(words) - sum(b - a - n for a, b, n in loops(words))


def drops(old, new, lo, hi):
    """Is there a spot where the old words had talk (15 words in 15 seconds) and the new ones have next to nothing?"""
    stuck = {i for a, b, n in loops(old) for i in range(a + n, b)}
    t_old, t_new = [middle(w) for i, w in enumerate(old) if i not in stuck], [middle(w) for w in new]
    t = lo
    while t < hi:
        if sum(t <= x < t + 15 for x in t_old) >= 15 and sum(t <= x < t + 15 for x in t_new) <= 3:
            return True
        t += 5
    return False


def stretches(words):
    """[(start, end)] in seconds, of everything worth listening to again."""
    found = sorted([(words[a]["start"], words[b - 1]["end"]) for a, b in runs(words)] +
                   [(words[a]["start"], words[b - 1]["end"]) for a, b, _ in loops(words)])
    out = []
    for a, b in found:
        if out and a - out[-1][1] < JOIN:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


def middle(w):
    return (w["start"] + w["end"]) / 2


def pieces(words, lo, hi, longest):
    """Cut lo-hi into pieces of about `longest` seconds, each at the longest pause near the cut, so no word is split."""
    out = []
    while hi - lo > longest * 1.25:
        near = [(b["start"] - a["end"], (a["end"] + b["start"]) / 2) for a, b in zip(words, words[1:])
                if lo + longest * 0.75 <= a["end"] and b["start"] <= lo + longest * 1.1]
        at = max(near)[1] if near else lo + longest
        out.append((lo, at))
        lo = at
    return out + [(lo, hi)]


def part_of(seg, words):
    return {**seg, "start": words[0]["start"], "end": words[-1]["end"], "text": "".join(w["word"] for w in words), "words": words}


def swap(segs, lo, hi, new):
    """segs with everything said between lo and hi replaced by `new`."""
    out = []
    for s in segs:
        ws = s.get("words")
        if not ws or end_of(s) <= lo or start_of(s) >= hi:
            out.append(s)
            continue
        for part in ([w for w in ws if middle(w) < lo], [w for w in ws if middle(w) > hi]):
            if part:
                out.append(part_of(s, part))
    return sorted(out + new, key=start_of)


def listen_to(listen, lo, hi):
    """What is heard between lo and hi, with times on the episode's clock."""
    out = []
    for s in listen(lo, hi):
        ws = [{**w, "start": w["start"] + lo, "end": w["end"] + lo} for w in s.get("words") or []]
        if ws:
            out.append(part_of(s, ws))
    return out


def better(segs, listen, lo, hi):
    """The best version of lo-hi: the old one (None), a new one, or two halves done separately if the new one slips as well."""
    old = [w for w in words_of(segs) if lo <= middle(w) <= hi]
    new = listen_to(listen, lo, hi)
    ws = words_of(new)
    bad = badness(ws)
    good = bad < badness(old) and size(ws) >= COMPLETE * size(old) and not drops(old, ws, lo, hi)
    if good and not bad:
        return new
    if hi - lo >= 2 * SMALLEST:
        (a, b), *rest = pieces(old, lo, hi, (hi - lo) / 2 / 1.1)
        halves = []
        for x, y in ((a, b), (b, hi)) if rest else ():
            half = better(segs, listen, x, y)
            halves += half if half is not None else inside(segs, x, y)
        ws = words_of(halves)
        if ws and size(ws) >= COMPLETE * size(old) and not drops(old, ws, lo, hi) and badness(ws) < (bad if good else badness(old)):
            return halves
    return new if good else None


def inside(segs, lo, hi):
    out = []
    for s in segs:
        ws = [w for w in s.get("words") or [] if lo <= middle(w) <= hi]
        if ws:
            out.append(part_of(s, ws))
    return out


def cut_loops(segs):
    """A loop that a fresh listen didn't cure is kept once instead of dozens of times."""
    for _ in range(100):
        ws = words_of(segs)
        found = loops(ws)
        if not found:
            break
        a, b, n = found[0]
        segs = swap(segs, middle(ws[a + n]), middle(ws[b - 1]), [])
    return segs


def redo(segs, listen):
    """segs: Whisper segments with word timestamps. listen(start, end) -> the segments heard in that stretch, with times counted from
    `start`. Returns (segments, report); report = {'fixed': [(start, end)], 'left': [(start, end)]}."""
    report = {"fixed": [], "left": []}
    for lo, hi in stretches(words_of(segs)):
        for a, b in pieces(words_of(segs), lo, hi, PIECE):
            new = better(segs, listen, a, b)
            if new is not None:
                segs = swap(segs, a, b, new)
                report["fixed"].append((a, b))
    segs = cut_loops(segs)
    report["left"] = stretches(words_of(segs))
    return segs, report
