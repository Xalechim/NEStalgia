# Transcription tooling

Local, free transcripts (paragraphs with timestamps, no speaker labels). Nothing here uploads audio.

## Setup (already done on Mike's Mac)

- Python venv at `~/.venvs/nestalgia` with `mlx-whisper`, `imageio-ffmpeg`, `markdown`, `pillow`, `beautifulsoup4`, `anthropic`.
- `ffmpeg` symlinked into the venv's `bin/` (from `imageio-ffmpeg`), so run with `export PATH=$HOME/.venvs/nestalgia/bin:$PATH`.
- Whisper `mlx-community/whisper-large-v3-turbo` downloads itself into the Hugging Face cache.
  (`~/.nestalgia-models/` held the speaker-recognition models and voice profiles from the retired speaker experiment; it can be deleted.)

## How this folder is organized

```
scripts/
  Update Everything.command      MAIN: the one to double-click after anything happens (new episode, new verdict, new mixes)
  Transcribe Episode.command     MAIN: make the transcript for specific episodes you name
  sub-commands/                  the commands the main ones run (each also works by itself when double-clicked)
    Refresh Feed and Spreadsheet.command    feed, cover art, spreadsheet verdicts/genres, Up next box, Wikipedia intros, box art
    Check for New Episodes.command          transcript + audio shift for new episodes
    Measure Audio Offsets.command           click-to-play timing for any transcript without it
    Make Links.command                      links for the Links tab (lists what's missing; does them if an API key is set up)
    Transcribe Patreon Episodes.command    transcripts for Bytes and SNEStalgia (Patreon-only), saved to iCloud and never to GitHub
    Add Wikipedia Intros.command            just the Wikipedia intros (also part of Refresh)
    Strip Speakers.command                  one-time converter for old speaker-labelled transcripts
    _common.sh                              shared setup used by all of them
  python/                        the Python scripts those commands run (plus tests/, and khinsider_lookup.js used by download_game_music.py)
```

**Update Everything** runs, in order: Refresh Feed and Spreadsheet, Check for New Episodes, Measure Audio Offsets, Make Links, Transcribe Patreon Episodes, then publishes
everything once (it shows what changed and asks first; only `data`, cover art, the episode index and `transcripts` are ever committed).
When a main command runs a sub-command it sets `NES_LAUNCHER=1`, which makes the sub-command skip its own pauses and publishing.
The same refresh as step 1 also runs by itself on GitHub every 4 hours (and Friday mornings, see below), so a verdict added to the spreadsheet shows up on the site within a few hours.
Not part of the launcher because they need a person at the keyboard: making a Links tab without an API key (ask Claude Code: `/make-links 449`),
getting KHInsider music and Audition project folders (`python/make_project_folders.py`, `python/download_game_music.py`).

## Scripts (in `python/`)

- `transcribe.py AUDIO --out transcripts/NNN-name --title "NNN - Name"` writes `NNN-name.md` (paragraphs, each starting with a `[mm:ss]` timestamp)
  and `NNN-name.vtt` (sentence-level subtitles). About 70 seconds for a 25-minute episode.
  The `--title` also tells Whisper the game's name, which fixes many misheard titles.
- `drift.py` (used by `transcribe.py`) looks for stretches where Whisper lost its punctuation (120 words without a full stop) or got stuck repeating a
  phrase, and listens to them again in pieces of about 4 minutes. A new piece is used only if it is tidier and about as complete. A badly
  affected episode takes up to twice as long. Runs before `recheck.py`.
- `recheck.py` (used by `transcribe.py`) looks for stretches of 15 s or more with no words, doubts short lines next to them (Whisper makes some up),
  listens to each one again, and keeps only what was heard clearly. The window lists what it recovered and any stretch of 30 s or more that is
  still empty (usually a music clip). It adds a few short extra listens per episode.
- `paragraphs.py` turns sentences into paragraphs: a pause of 1.6 s or more always breaks; text longer than ~760 characters is split at its
  best internal break (longer pause + change of vocabulary = new subject); pieces under ~170 characters are folded into a neighbour.
- `strip_speakers.py` (double-click `Strip Speakers.command`) converts old speaker-labelled transcripts in bulk: timing from the `.vtt`,
  speaker names dropped, regrouped into paragraphs, word count verified unchanged, idempotent, offline. `--dry-run` previews.
- `bytes_info.py` / `bytes_art.py`: the NEStalgia Bytes episodes (Patreon-only) on the site. `bytes_info.py` reads the spreadsheet's "Byte" rows
  (a row with no number follows the one before it; a typo'd number or a future date is skipped) into `data/bytes-info.json`; add a
  spreadsheet column whose header contains "Patreon" and paste each post's address in it to link a Bytes page straight to its Patreon post
  (otherwise it points to the Patreon page). `bytes_art.py` makes each cover: the Famicom/NES box scan from the libretro library if the game is
  there, else a generated "BYTES" cover; put your own picture at `assets/episode-art/nb-NNN-name.jpg` to override. Bytes pages have no player,
  notes, transcript or links. Both run inside `update_from_feed.py`.
- `patreon_transcripts.py` (double-click `Transcribe Patreon Episodes.command`, also a step of Update Everything) makes transcripts for the Patreon-only
  shows. It looks in iCloud Mixes for `NB 022 - Sweet Home.mp3` (Bytes) and `SNES 003 - FZero.mp3` (SNEStalgia), skips a `_FREE` cut when the full mix exists,
  skips episodes that already have a transcript, and writes `nb-022-sweet-home.md/.vtt` and `snes-003-f-zero.md/.vtt` into
  iCloud `10_NEStalgia/Patreon Transcripts/Bytes` and `.../SNEStalgia`. They are never written into the repo (it is public) and never committed or put on
  the website; attach them to the Patreon posts by hand. Titles come from `data/bytes-info.json` (Bytes) and `episodes/snes/` show notes (SNEStalgia),
  else the mix's file name. `--bytes 22 40-45`, `--snes 3`, `--redo`, `--dry-run`. Test: `python3 scripts/python/tests/test_patreon_transcripts.py`.
- `audio_offsets.py` measures the shift between your final mix (what transcript timestamps are measured on) and the audio the podcast host
  serves (Megaphone inserts pre-rolls: 56-60 s on most recent episodes, 0 on others). It aligns loudness envelopes using only the first
  and last few MB of the hosted file (a full alignment is the fallback if the shift changes mid-episode) and writes
  `data/audio-offsets.json` as `{"446": [[0, 60.2]]}`. The site's `player.js` adds it when a timestamp is clicked. Run by `run_episode.py`.
- `new_episodes.py` (double-click `Check for New Episodes.command`) is the whole workflow for new episodes: fetch the feed, find episodes not yet
  handled (state in `data/pipeline-state.json`: guids seen + a waiting list for episodes without a final mix), run `update_from_feed.py`
  (data, art, index), `transcribe.py`, `audio_offsets.py`, optionally `make_links.py`, commit only its own paths, `git pull --rebase -X theirs`,
  push, then watch the `Deploy website` run for that commit (via `gh`) and check the new pages return 200. First run baselines the back catalog
  except recent untranscribed episodes. `--dry-run`, `--no-publish`, `--episodes N`, `--redo`, `--links`, `--use-hosted-audio`,
  `--install-schedule` (a launchd agent, opt-in). Logs to `~/Library/Logs/nestalgia-new-episodes.log`. The Friday GitHub workflow
  (`update-site.yml`) publishes new episodes on its own; the two don't conflict (generated files from this script win a rebase).
- Tests: each `scripts/python/tests/test_*.py` runs by itself, for example `python3 scripts/python/tests/test_new_episodes.py`. GitHub runs all of them
  (`tests.yml`) when the scripts or workflows change.

## Auto-update from the feed

`.github/workflows/update-site.yml` runs on GitHub (not on your Mac) and does the whole job of putting a new episode on the site; see
[`docs/HANDBOOK.md`](../docs/HANDBOOK.md) for the picture. It runs `scripts/python/watch_feed.py`, which on a Friday before 9am Eastern does one
update and then checks the feed every ~90 seconds until a new numbered episode appears (episodes come out anywhere from about 2am to 6:30am
Eastern), and on any other run does a single update. An update is `scripts/python/update_from_feed.py`, which:

1. downloads cover art for new episodes (resized to 1000 px JPEG),
2. rebuilds `data/episodes.json` and `episodes.csv` (an episode dated in the future is never published early),
3. rebuilds `episodes/README.md`,
4. measures the click-to-play timing of a newly published episode from its mix fingerprint (`data/mix-fingerprints/NNN.json`, saved when the
   transcript was made; see `audio_offsets.py --from-fingerprints`),
5. moves the Up next box on to the following episode once the feed has caught up, using the cover saved in `data/up-next-art/NNN.jpg`
   (copied from iCloud by this Mac; see `next_episode.stage_upcoming_art`),
6. refreshes the spreadsheet data (`data/game-info.json`), Wikipedia intros, and swaps generic covers for NES box art,

and commits the result as "Auto-update (feed spreadsheet ...)", naming what changed, then calls `deploy-site.yml` (which ends by announcing the
episode on Discord). If nothing is new, it does nothing. It does not make show notes or transcripts; the transcript stays manual (the double-click
tool), and the review and links are written by the Claude routine ahead of time.
Run the same update by hand with `python3 scripts/python/update_from_feed.py` (needs `pip install pillow numpy markdown`, and ffmpeg for the timing step), or press
**Run workflow** on the Actions tab. Where each episode stands: `python3 scripts/python/pipeline_status.py --board`.
Because GitHub's scheduler skips runs, a second clock (the Claude "Friday clock" routine, which runs `scripts/python/clock.py` every hour early on Friday mornings)
pushes a change in `kick/` when the update isn't running, which also starts this workflow.

## Links tab (make_links.py)

`make_links.py` turns a transcript into `data/links/NNN-game-name.json`, which the site shows on the episode's Links tab.
1. Claude (`claude-opus-5-5`, structured output) lists everything referenced, with timestamps.
2. Claude with the web search tool finds reference-site and other pages. Wikipedia is resolved separately through the Wikipedia API
   (exact title, then a strict search fallback; disambiguation pages rejected).
3. Verification: a non-Wikipedia URL is kept only if it appeared in the web search results and still loads. Episode titles that match a
   NEStalgia episode become "Our episode" links.
`/make-links N` (`.claude/commands/make-links.md`) is the no-API-key route: Claude Code does steps 1-2 by hand, writes a proposals file (with `searched_urls`),
and `--check-proposals` / `--from-proposals` run the same verification. Run `python3 scripts/python/tests/test_make_links.py` for the offline tests (fake client, no key needed). Key: `~/.config/nestalgia/anthropic_key`
or `ANTHROPIC_API_KEY`. `--dry-run` shows the size of a request without spending anything; `--from-proposals FILE` verifies links from a
file (used for the episode 446 sample). The API route has not been used for real yet: every links file so far was made by Claude Code.

## History: why there are no speaker labels

Speaker labeling was built and then retired (the code is in git history, commits before "Remove speaker names").
- Unsupervised diarization (sherpa-onnx pyannote segmentation with 3D-Speaker, WeSpeaker and TitaNet embeddings) failed on this show: it split the three hosts into 1-2 clusters, or 41 when auto-detecting.
- Labeling from each host's own mic recording was accurate but only possible for about the last 20 episodes (Audition projects NES 438-454).
- Voice recognition trained on the final mixes scored 81% of sentences (90% of airtime) on a held-out episode, and only 62% on 1-2 second replies. Not good enough to publish.
- Decision: publish transcripts as timestamped paragraphs with no speaker names.

## Whisper findings

- `condition_on_previous_text=True` is required; with it off, about half of the segments come out lowercase with no punctuation.
- After a music clip Whisper can miss a minute or two of talk and write "Thank you." instead (450 at 25:22, 398 at 19:43). A fresh listen to just
  that stretch hears it. Text invented over music gives itself away: average log probability around -1.6, or word certainty under 0.6; real
  talk scored above -0.4 and 0.8 (`recheck.py`).
- Because of `condition_on_previous_text`, one stumble can turn the rest of an episode into a lowercase run without punctuation (103 from 21:39,
  433 from 18:26) or a repeated phrase (442 at 25:09). A fresh listen from that point comes out clean (`drift.py`).
- Whisper loops on laughter or outro music ("Ha ha ha." repeated); `transcribe.py` drops runaway repeats.
- `large-v3` is no better than `large-v3-turbo` here and about 12x slower.
