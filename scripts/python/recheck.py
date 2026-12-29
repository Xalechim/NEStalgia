"""Find talk that Whisper skipped, and listen to those stretches again.

On this show Whisper sometimes goes deaf after a music clip: a minute or two of conversation turns into nothing, or into a stray
"Thank you." Listening again to just that stretch, starting fresh, usually hears it. So transcribe.py calls recover(), which
  1. sets aside the lines next to a long hole that it may have made up,
  2. listens again to every hole of GAP seconds or more, and
  3. keeps only what it heard clearly, and puts back a set-aside line only if that was clear and nothing replaced it. Over music Whisper invents text, but it is unsure of it, and its own scores show that.

Pure Python: the listening itself is a function passed in, so the tests run without a model.
"""
import re

GAP = 15.0        # seconds without a word before a stretch is listened to again
INTRO = 45.0      # the theme song plays in here on every episode; don't listen to it again
PAD = 2.0         # extra seconds on each side of a stretch, so its first and last words are not cut off
REPORT = 30.0     # a hole this long that is still empty afterwards is reported
NEARBY = 90.0     # seconds on each side of a hole to check for the same words before adding any
MIN_LOGPROB = -0.8   # clear speech scores about -0.05 to -0.4; text invented over music mostly scores -1.6 or lower
MIN_WORD_PROB = 0.7  # average certainty per word: clear speech 0.8 and up, invented text mostly under 0.6

SHORT = 6            # a first-pass line of this many words or fewer beside a hole is doubted
REACH = 3            # how many ordinary short lines in a row to doubt on each side of a hole

PHANTOM = re.compile(r"((thank you( (so|very) much)?|thanks for (listening|watching)|we'll be right back|((we'll|i'll) )?see you next time|"
                     r"to be continued|bye([ -]bye)*|you|the end|(outro |intro )?music|n[aeo]st[ae]li?gia)( |$))+", re.I)


def norm(text):
    return re.sub(r"[^a-z0-9' -]", "", text.lower()).strip()


def is_phantom(text):
    """A stock phrase Whisper makes up over music or silence, or no words at all."""
    t = norm(text)
    return not t or bool(PHANTOM.fullmatch(t))


def start_of(seg):
    return seg["words"][0]["start"] if seg.get("words") else seg["start"]


def end_of(seg):
    return seg["words"][-1]["end"] if seg.get("words") else seg["end"]


def is_stretched(seg):
    """A few words spread over many seconds ("I don't know." lasting 4 seconds): Whisper filling a stretch it did not understand."""
    n = len(seg["text"].split())
    return n <= SHORT and end_of(seg) - start_of(seg) >= 2.5 and n / (end_of(seg) - start_of(seg)) < 1.2


def doubt(segs):
    """Set aside the lines beside each long hole that Whisper may have made up. Besides stock phrases it writes ordinary ones there
    ("I don't know."), so any short line next to a hole is doubted; recover() then listens again and decides. The stock phrases that
    close the episode are left alone: there 'Thank you' and 'Bye' are real. Returns (kept, doubted)."""
    last = next((i for i in range(len(segs) - 1, -1, -1) if not is_phantom(segs[i]["text"])), -1)
    end = last
    while end + 1 < len(segs) and start_of(segs[end + 1]) - end_of(segs[end]) < GAP:
        end += 1
    doubted = set(range(end + 1, len(segs)))  # stock phrases after the closing music are not part of the goodbye

    def step(i, by, plain):
        """Doubt lines outward from a hole."""
        while 0 <= i <= last and i not in doubted:
            s = segs[i]
            if not (is_phantom(s["text"]) or is_stretched(s)):
                if len(s["text"].split()) > SHORT or plain >= REACH:
                    return
                plain += 1
            doubted.add(i)
            i += by

    # the theme's "Nostalgia!" written over and over, in place of the welcome
    chant = next((i for i in range(1, last) if start_of(segs[i]) < INTRO and all(re.fullmatch(r"n[aeo]st[ae]li?gia", norm(s["text"])) for s in segs[i : i + 3])), None)
    for i in range(last):
        if start_of(segs[i + 1]) - end_of(segs[i]) >= GAP and start_of(segs[i + 1]) > INTRO or i == chant:
            step(i, -1, 0)
            step(i + 1, 1, 0)
    return [s for i, s in enumerate(segs) if i not in doubted], [segs[i] for i in sorted(doubted)]


def find_gaps(segs):
    """[(start, end)] of the long stretches without a word, between the first and the last words of the episode."""
    # normally only the theme song plays in the first seconds; if the welcome is missing, listen there too
    opening = " ".join(s["text"] for s in segs if start_of(s) < 2 * INTRO).lower()
    intro = INTRO if "welcome to" in opening else 0.0
    times = [(w["start"], w["end"]) for s in segs for w in (s.get("words") or [s])]
    return [(a_end, b_start) for (_, a_end), (b_start, _) in zip(times, times[1:]) if b_start - a_end >= GAP and b_start > intro]


def is_clear(seg):
    """Did Whisper hear this well enough to trust it?"""
    words = seg.get("words") or []
    if not words or is_phantom(seg["text"]):
        return False
    certainty = sum(w.get("probability", 1.0) for w in words) / len(words)
    return seg.get("avg_logprob", 0.0) >= MIN_LOGPROB and seg.get("compression_ratio", 1.0) <= 2.4 and certainty >= MIN_WORD_PROB


def overlap(left, right, most=8):
    """How many words at the end of `left` are repeated at the start of `right`."""
    a, b = [norm(w["word"]) for w in left], [norm(w["word"]) for w in right]
    return next((k for k in range(min(most, len(a), len(b)), 0, -1) if a[-k:] == b[:k]), 0)


def words_of(segs):
    return [w for s in segs for w in (s.get("words") or [])]


def spoken(words):
    return norm(" ".join(w["word"] for w in words).replace("-", " ")).split()


def repeats(words, nearby):
    """Is this already in the transcript close by? Whisper's timing can slip around a music clip, so a hole can sit next to its own text."""
    a, b = spoken(words), spoken(nearby)
    if len(a) < 4:  # too short to tell: "Yeah, okay." is said all the time
        return False
    runs = {tuple(b[i : i + 4]) for i in range(len(b) - 3)}
    mine = [tuple(a[i : i + 4]) for i in range(len(a) - 3)]
    return sum(r in runs for r in mine) / len(mine) >= 0.5


def punctuated(found):
    text = "".join(w["word"] for ws in found for w in ws)
    n = len(text.split())
    return n < 20 or len(re.findall(r"[.?!]", text)) * 40 >= n


def hear(listen, start, lo, hi, nearby):
    """The clearly heard words between lo and hi, one list per segment, listening from `start`."""
    found = []
    for seg in listen(start, hi + PAD):
        if not is_clear(seg):
            continue
        words = [{**w, "start": w["start"] + start, "end": w["end"] + start} for w in seg["words"]]
        words = [w for w in words if lo <= (w["start"] + w["end"]) / 2 <= hi]  # the padding is already in the transcript
        if words:
            found.append(words)
    known = [repeats(ws, nearby) for ws in found]
    # a scrap next to a repeated line belongs to it
    scrap = [len(ws) < 6 and any(known[max(0, i - 1) : i + 2]) for i, ws in enumerate(found)]
    return [ws for ws, k, s in zip(found, known, scrap) if not (k or s)]


def hear_well(listen, lo, hi, nearby):
    """hear(), and if the text came out as one long lowercase run (music at the start makes Whisper forget its style), again from where the
    talking starts. A tidier version is only used if it is as complete."""
    found = hear(listen, max(0.0, lo - PAD), lo, hi, nearby)
    if found and not punctuated(found):
        size, first = sum(map(len, found)), found[0][0]["start"]
        for lead in (1.0, 3.0):
            again = hear(listen, max(0.0, first - lead), lo, hi, nearby)
            if punctuated(again) and sum(map(len, again)) >= 0.9 * size:
                return again
    return found


def recover(segs, listen):
    """segs: Whisper segments with word timestamps. listen(start, end) -> the segments heard in that stretch of the audio, with times
    counted from `start`.
    Returns (segments, report); report = {'dropped': n, 'recovered': [(start, end, words)], 'empty': [(start, end)]}."""
    segs, doubted = doubt(segs)
    report = {"dropped": 0, "recovered": [], "empty": []}
    heard = []  # when each recovered word was said
    for lo, hi in find_gaps(segs):
        before = [s for s in segs if start_of(s) < lo]
        after = [s for s in segs if start_of(s) >= hi]
        nearby = [w for w in words_of(segs) if lo - NEARBY <= w["start"] <= hi + NEARBY]
        found = hear_well(listen, lo, hi, nearby)
        if found:
            found[0] = found[0][overlap(words_of(before), found[0]):]
            tail = overlap(found[-1], words_of(after))
            found[-1] = found[-1][: len(found[-1]) - tail]
        new = [{"start": ws[0]["start"], "end": ws[-1]["end"], "text": "".join(w["word"] for w in ws), "words": ws} for ws in found if ws]
        if new:
            # a segment can have a hole inside it, so split it there to keep everything in time order
            split = []
            for s in segs:
                a, b = ([w for w in s.get("words") or [] if w["start"] < lo], [w for w in s.get("words") or [] if w["start"] >= hi])
                if a and b:
                    split += [{**s, "start": p[0]["start"], "end": p[-1]["end"], "text": "".join(w["word"] for w in p), "words": p} for p in (a, b)]
                else:
                    split.append(s)
            segs = sorted(split + new, key=start_of)
            heard += [(w["start"] + w["end"]) / 2 for w in words_of(new)]
            report["recovered"].append((new[0]["start"], new[-1]["end"], sum(len(s["words"]) for s in new)))
        elif hi - lo >= REPORT:
            report["empty"].append((lo, hi))
    # a doubted line stays if it was heard clearly the first time and the second listen put nothing in its place
    for s in doubted:
        a, b = start_of(s), end_of(s)
        if is_clear(s) and not is_stretched(s) and not any(a <= t <= b for t in heard):
            segs.append(s)
        else:
            report["dropped"] += 1
    return sorted(segs, key=start_of), report
