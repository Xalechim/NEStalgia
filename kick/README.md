# kick

Changing a file in this folder starts the website's update workflow (`.github/workflows/update-site.yml`) straight away.

GitHub's own scheduler is unreliable (it skips and delays runs), so the Claude "NEStalgia Friday clock" routine (`scripts/python/clock.py`) runs every hour
early on Friday mornings. If the new episode is out but not on the website, or it isn't out yet and no update is running to wait for it, it writes the
time to `last-kick.txt` and pushes. A push is the one
trigger GitHub never drops. You can do the same by hand: edit `last-kick.txt`, commit, push.
Nothing here is published on the website.
