# Episode artwork

Cover art for every item in the podcast feed and every NEStalgia Bytes episode, as JPEGs up to 1000 px.

- `NNN-game-name.jpg`: a numbered episode. The numbers match `episodes/`.
- `nb-NNN-name.jpg`: a Bytes episode. Made by `scripts/python/bytes_art.py`; put your own picture at the same name to replace it.
- Everything else: specials and one-offs.

New covers arrive by themselves when an episode reaches the feed. Which file belongs to which episode is in `data/episodes.json` (`art`).
An episode whose feed cover is the plain NEStalgia logo gets the game's NES box art instead (`scripts/python/box_art.py`).
