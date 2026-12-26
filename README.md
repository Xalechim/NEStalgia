# NEStalgia

A podcast covering the NES library one game at a time: history, development stories, trivia, and the **Essential Games List Vote**.

## Repo layout

| Folder | What's in it |
| --- | --- |
| `episodes/` | Show notes, one file per episode, with an [index](episodes/README.md) |
| `transcripts/` | A timestamped transcript of every published episode (`.md`, plus `.vtt` subtitles) |
| `reviews/` | The written review shown on each episode's page ([how they're written](reviews/README.md)) |
| `articles/` | The website's articles, one plain-text file each ([how to add one](articles/README.md)) |
| `research/` | Deep-dive research and reference material (e.g. the NES Zapper) |
| `assets/branding/` | Logos, social, Twitch, Patreon and web art |
| `assets/episode-art/` | Cover art for every episode in the feed and the Bytes episodes (1000 px JPEGs); [about the files](assets/episode-art/README.md) |
| `data/` | Every episode as JSON and CSV (title, date, length, links), with a [field guide](data/README.md). Generated, so not edited by hand |
| `site-src/` | The website's pages, styles and scripts |
| `scripts/` | The [tools](scripts/README.md) that build and update the site and make transcripts |
| `kick/` | Changing a file here starts the website update ([why](kick/README.md)) |
| `docs/` | The [team handbook](docs/HANDBOOK.md): how the site is built and updated, and what to do when something happens |

Audio, Audition sessions, and PSDs are kept out of the repo (see `.gitignore`).

Spotted a mistake? See [CONTRIBUTING.md](CONTRIBUTING.md). Found a security problem? See [SECURITY.md](SECURITY.md).

## Episodes

Show notes and outlines for more than 400 main episodes, plus specials and SNEStalgia, are in [`episodes/`](episodes/README.md). Episode numbers match the [podcast feed](https://nestalgiacast.com).

## Listen and follow

- Website, with search across notes and transcripts: [nestalgiacast.com](https://nestalgiacast.com)
- Apple Podcasts: [NEStalgia](https://itunes.apple.com/us/podcast/nestalgia/id1342922798)
- Spotify: [NEStalgia](https://open.spotify.com/show/1SoG0RFa4nPk0YqaXW6vRi)
- RSS feed: [anchor.fm/s/5808ab8/podcast/rss](https://anchor.fm/s/5808ab8/podcast/rss)
- Patreon: [patreon.com/nestalgia](https://www.patreon.com/nestalgia)
- Twitch: [twitch.tv/nestalgia](https://www.twitch.tv/nestalgia)
- SoundCloud: [soundcloud.com/nestalgiacast](http://soundcloud.com/nestalgiacast)
- Episode spreadsheet (publisher, developer, publish date and verdict for every episode): [Google Sheet](https://docs.google.com/spreadsheets/d/1r5WpTbM0EYLbr1ylXthvf57HWgjo1iScI_c5HKgfSKc/edit?usp=sharing)

## License

The show notes, outlines, research and transcripts are licensed under
[Creative Commons Attribution-NonCommercial 4.0](https://creativecommons.org/licenses/by-nc/4.0/) (see [LICENSE](LICENSE)).
You can share and adapt them with credit to NEStalgia, but not for commercial use.

This license does **not** cover:

- Game artwork, box art, arcade flyers, screenshots and logos belonging to their respective owners. This includes the cover art in `assets/episode-art/`.
- The NEStalgia name, logo and branding in `assets/branding/`.
- Podcast audio, which is not in this repository.
