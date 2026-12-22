"""Publish the next due Go North post to Instagram.

Runs in GitHub Actions. Reads schedule.json, finds the oldest post whose
date + time (Europe/Bucharest) has passed and that is not in posted.json yet,
publishes its image with the caption, and records the result in posted.json
so a post is never published twice.

Environment:
  IG_TOKEN    access token (GitHub secret)
  IG_USER_ID  Instagram professional account ID
  POST_CODE   optional: publish this code (e.g. 04.2) instead of the next due one
  DRY_RUN     "true" = create the media container but do NOT publish
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com/v27.0"
REPO_RAW = "https://raw.githubusercontent.com/raulserban/iliaCollectionsGoNorth/main"
HERE = os.path.dirname(os.path.abspath(__file__))
TZ = ZoneInfo("Europe/Bucharest")
MIN_GAP = datetime.timedelta(minutes=90)  # never two posts closer than this

TOKEN = os.environ["IG_TOKEN"].strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "17841436317512489").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
POST_CODE = os.environ.get("POST_CODE", "").strip()
STORY_TEST = os.environ.get("STORY_TEST", "").strip()  # day number, e.g. 1: test that day's story


def log(msg):
    print(msg.replace(TOKEN, "***"), flush=True)


def api(method, path, params=None, attempts=4):
    params = dict(params or {})
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params)
    url = f"{GRAPH}/{path}"
    for i in range(1, attempts + 1):
        try:
            if method == "GET":
                req = urllib.request.Request(f"{url}?{data}")
            else:
                req = urllib.request.Request(url, data=data.encode(), method="POST")
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            log(f"HTTP {e.code} on {method} {path} (attempt {i}): {body}")
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"Instagram API error: {body}".replace(TOKEN, "***"))
        except (urllib.error.URLError, TimeoutError) as e:
            log(f"Network error on {method} {path} (attempt {i}): {e}")
        time.sleep(10 * i)
    raise SystemExit(f"Giving up on {method} {path}")


def wait_finished(container_id):
    for _ in range(30):
        st = api("GET", container_id, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Container status {st}")
        time.sleep(5)
    raise SystemExit("Container not ready in time")


def due_at(p):
    d = datetime.date.fromisoformat(p["date"])
    hh, mm = map(int, p["time"].split(":"))
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)


def publish_post(schedule, posted, posted_path, now):

    if POST_CODE:
        post = next((p for p in schedule if p["code"] == POST_CODE), None)
        if not post:
            raise SystemExit(f"Post {POST_CODE} not in schedule")
    else:
        # Rule: a post may go out LATE, never EARLY. Each run publishes at most
        # one post: the oldest one that is due and not yet published.
        due = [p for p in schedule if due_at(p) <= now and p["code"] not in posted]
        if not due:
            nxt = next((p for p in schedule if due_at(p) > now), None)
            log(f"Nothing due now ({now:%Y-%m-%d %H:%M} Bucharest). Next: "
                + (f"{nxt['code']} at {due_at(nxt):%Y-%m-%d %H:%M}" if nxt else "none"))
            return
        post = min(due, key=due_at)
        # Catch-up safety: keep at least 90 minutes between posts.
        last = max((v.get("timestamp") or "" for k, v in posted.items() if not k.startswith("story-")), default="")
        if last:
            last_dt = datetime.datetime.strptime(last, "%Y-%m-%dT%H:%M:%S%z")
            if now - last_dt < MIN_GAP:
                log(f"{post['code']} is due, but the last post was at "
                    f"{last_dt.astimezone(TZ):%H:%M}. Waiting (min. 90 min between posts).")
                return
        late = int((now - due_at(post)).total_seconds() // 60)
        log(f"{post['code']} was due at {due_at(post):%Y-%m-%d %H:%M} ({late} min late).")

    code = post["code"]
    if code in posted and not DRY_RUN:
        log(f"{code} already posted: {posted[code].get('permalink')}. Skipping.")
        return

    log(f"Post {code} - {post['title']} | dry_run={DRY_RUN}")
    # Safety net: if the same caption is among the latest posts, don't post again.
    recent = api("GET", f"{IG_USER_ID}/media", {"fields": "caption,permalink", "limit": "5"})
    for m in recent.get("data", []):
        if (m.get("caption") or "").strip() == post["caption"].strip() and not DRY_RUN:
            log(f"{code} already on Instagram: {m.get('permalink')}. Skipping.")
            return

    image_url = f"{REPO_RAW}/{post.get('image', f'posts/{code}.jpg')}"
    c = api("POST", f"{IG_USER_ID}/media", {"image_url": image_url, "caption": post["caption"]})
    log(f"  container {c['id']}")
    wait_finished(c["id"])

    if DRY_RUN:
        log("DRY RUN OK - everything is ready, nothing was published.")
        return

    media = api("POST", f"{IG_USER_ID}/media_publish", {"creation_id": c["id"]})
    info = api("GET", media["id"], {"fields": "permalink,timestamp"})
    log(f"PUBLISHED {code}: {info.get('permalink')}")
    posted[code] = {"title": post["title"], "media_id": media["id"],
                    "permalink": info.get("permalink"), "timestamp": info.get("timestamp")}
    with open(posted_path, "w") as f:
        json.dump(posted, f, indent=2, ensure_ascii=False)


STORY_TIME = (8, 45)  # daily story (the morning post, 9:16) at 08:45 Bucharest


def publish_story(schedule, posted, posted_path, now):
    """Post today's story: stories/DD.jpg, the 9:16 version of the morning post."""
    days = sorted({p["date"] for p in schedule})
    due = []
    for d in days:
        dd = datetime.date.fromisoformat(d)
        at = datetime.datetime(dd.year, dd.month, dd.day, *STORY_TIME, tzinfo=TZ)
        key = f"story-{dd.day:02d}" if dd.month == 1 else f"story-{d}"
        # only today's story: a missed story is skipped, never posted on another day
        if at <= now and dd == now.date() and key not in posted:
            due.append((key, d))
    if not due:
        return
    key, d = due[0]
    dd = datetime.date.fromisoformat(d)
    # Safety net: if a story already went out today, don't post another one.
    live = api("GET", f"{IG_USER_ID}/stories", {"fields": "timestamp"}).get("data", [])
    for st in live:
        ts = datetime.datetime.strptime(st["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(TZ)
        if ts.date() == dd and not DRY_RUN:
            log(f"A story was already posted today at {ts:%H:%M}. Skipping.")
            return
    image = next((p.get("story") for p in schedule if p["date"] == d and p.get("story")),
                 f"stories/{dd.day:02d}.jpg")
    log(f"Story for {d} | dry_run={DRY_RUN}")
    c = api("POST", f"{IG_USER_ID}/media", {"image_url": f"{REPO_RAW}/{image}", "media_type": "STORIES"})
    log(f"  story container {c['id']}")
    wait_finished(c["id"])
    if DRY_RUN:
        log("DRY RUN OK (story) - nothing was published.")
        return
    media = api("POST", f"{IG_USER_ID}/media_publish", {"creation_id": c["id"]})
    log(f"PUBLISHED story for {d}: media {media['id']}")
    posted[key] = {"title": f"Story {d}", "media_id": media["id"],
                   "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")}
    with open(posted_path, "w") as f:
        json.dump(posted, f, indent=2, ensure_ascii=False)


def main():
    schedule = json.load(open(os.path.join(HERE, "schedule.json")))
    posted_path = os.path.join(HERE, "posted.json")
    posted = json.load(open(posted_path)) if os.path.exists(posted_path) else {}
    now = datetime.datetime.now(TZ)
    if STORY_TEST:
        publish_story_test(schedule)
        return
    publish_post(schedule, posted, posted_path, now)
    if not POST_CODE:
        publish_story(schedule, posted, posted_path, now)


def publish_story_test(schedule):
    """Manual test: create a story container for day STORY_TEST, never publish."""
    image = f"stories/{int(STORY_TEST):02d}.jpg"
    c = api("POST", f"{IG_USER_ID}/media", {"image_url": f"{REPO_RAW}/{image}", "media_type": "STORIES"})
    wait_finished(c["id"])
    log(f"STORY TEST OK - container {c['id']} ready for {image}, nothing was published.")


if __name__ == "__main__":
    main()
