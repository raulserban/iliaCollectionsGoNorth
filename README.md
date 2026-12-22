# iliaCollections | Go North

Automated publishing for the Instagram page **@iliacollections.go.north**: Nordic wisdom & wellbeing, 3 posts a day.

## How it works

- Each post has a date and a time in `schedule.json`: **08:30, 13:30 and 20:30 (Bucharest time)**.
- GitHub Actions runs `publish.py` every 30 minutes between 07:15 and 23:45 Bucharest.
- Every day at **08:45** the morning post is also published as an **Instagram Story** (`stories/DD.jpg`, 1080×1920). A missed story is skipped, never posted on another day.
- Each run publishes at most one post: the oldest one whose time has passed and that is not in `posted.json` yet. A post can go out late, never early, and never twice. Two posts are always at least 90 minutes apart.

## Files

| Path | What it is |
|---|---|
| `posts/DD.S.jpg` | the images, 1122×1402 JPEG. `01.1` = 1 January morning, `01.2` = noon, `01.3` = evening |
| `stories/DD.jpg` | the daily story images (9:16), made from the morning post |
| `schedule.json` | code, title, date, time and caption (with hashtags) for each post |
| `posted.json` | log of what was published, with links (created by the bot) |
| `publish.py` | the publishing script |
| `.github/workflows/publish.yml` | the schedule |

## Common tasks

- **Test without publishing:** Actions → *Publish Go North post* → *Run workflow* → enter a code (e.g. `01.1`), leave "Test only" checked.
- **Test a story:** same, but fill "story_test" with the day (e.g. `1`). It never publishes.
- **Publish one post manually:** same, enter the code and uncheck "Test only".
- **Change a caption, date or time:** edit `schedule.json` on GitHub.
- **Next month:** put the new images in a new folder (e.g. `posts/feb/01.1.jpg`) and add their entries to `schedule.json` with an `"image": "posts/feb/01.1.jpg"` field, so January's files are never overwritten.
- **New token:** Settings → Secrets and variables → Actions → `IG_TOKEN` → Update. Check the token's expiry date in Meta's Access Token Debugger and renew it before it expires.
