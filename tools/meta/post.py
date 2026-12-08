#!/usr/bin/env python3
"""Post queued Reels, carousels and images to Instagram and a Facebook Page.

Standard library only. Meta fetches media from public URLs on releasereadyhq.com
(files under /m/<token>/ in this repo), so the files must already be deployed.

Environment:
  META_PAGE_TOKEN   long-lived Page access token
  META_PAGE_ID      Facebook Page id
  META_IG_ID        Instagram professional account id (optional: skip Instagram if unset)
  SITE_BASE         default https://releasereadyhq.com (media is fetched from here)
  BRAND_TAG         hashtag every caption must contain, default #releaseready
  GRAPH_BASE        default https://graph.facebook.com
  GRAPH_VERSION     default v23.0

Flags: --check  --dry-run  --now YYYY-MM-DDTHH:MM (Pacific)  --allow-late  --only ID
"""
import argparse, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PT = ZoneInfo("America/Los_Angeles")
MAX_LATE = timedelta(hours=24)
GRAPH = os.environ.get("GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
VER = os.environ.get("GRAPH_VERSION", "v23.0")
SITE = os.environ.get("SITE_BASE", "https://releasereadyhq.com").rstrip("/")
BRAND_TAG = os.environ.get("BRAND_TAG", "#releaseready")
POLL_SECONDS = float(os.environ.get("META_POLL_SECONDS", "10"))
POLL_TRIES = int(os.environ.get("META_POLL_TRIES", "30"))


def due_time(item):
    d = datetime.strptime(item["date"] + " " + item["time"], "%Y-%m-%d %H:%M")
    return d.replace(tzinfo=PT)


def problems(item):
    out = []
    cap = item.get("caption", "")
    if item["platform"] == "ig":
        if len(cap) > 2200:
            out.append(f"caption {len(cap)} > 2200")
        if len(re.findall(r"(?<!\w)#\w+", cap)) > 30:
            out.append("more than 30 hashtags")
    if BRAND_TAG not in cap:
        out.append(f"missing {BRAND_TAG}")
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", cap):
        out.append("caption contains an email address")
    media = item.get("media", [])
    k = item["kind"]
    if k in ("reel", "image") and len(media) != 1:
        out.append(f"{k} needs exactly 1 media file")
    if k == "carousel" and not (2 <= len(media) <= 10):
        out.append("carousel needs 2 to 10 images")
    for m in media:
        p = os.path.join(ROOT, m)
        if not os.path.exists(p):
            out.append(f"missing file {m}")
        elif k != "reel" and os.path.getsize(p) > 8_000_000:
            out.append(f"image too large {m}")
        elif k != "reel" and not m.endswith((".jpg", ".jpeg")):
            out.append(f"image must be JPEG {m}")
        elif k == "reel" and not m.endswith(".mp4"):
            out.append(f"reel must be mp4 {m}")
    return out


def call(method, url, data=None, headers=None):
    body = None
    h = dict(headers or {})
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read().decode() or "{}"
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            err = json.loads(raw).get("error", {})
            msg = f"{err.get('message')} (code {err.get('code')}, subcode {err.get('error_subcode')})"
        except Exception:
            msg = raw[:300]
        raise RuntimeError(f"HTTP {e.code}: {msg}")
    return json.loads(raw)


def graph(method, path, token, data=None):
    url = f"{GRAPH}/{VER}/{path.lstrip('/')}"
    d = dict(data or {})
    d["access_token"] = token
    if method == "GET":
        return call("GET", url + "?" + urllib.parse.urlencode(d))
    return call("POST", url, d)


def url_ok(rel):
    u = f"{SITE}/{rel}"
    req = urllib.request.Request(u, method="GET", headers={"Range": "bytes=0-1023", "User-Agent": "releaseready-poster"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status in (200, 206)
    except Exception:
        return False


# ---------- Instagram ----------
def wait_container(cid, token):
    for _ in range(POLL_TRIES):
        s = graph("GET", cid, token, {"fields": "status_code,status"})
        code = s.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container {cid} {code}: {s.get('status')}")
        time.sleep(POLL_SECONDS)
    raise RuntimeError(f"Instagram container {cid} not ready in time")


def post_ig(item, token, ig_id):
    media = [f"{SITE}/{m}" for m in item["media"]]
    cap = item["caption"]
    if item["kind"] == "reel":
        c = graph("POST", f"{ig_id}/media", token, {"media_type": "REELS", "video_url": media[0], "caption": cap, "share_to_feed": "true"})["id"]
    elif item["kind"] == "image":
        c = graph("POST", f"{ig_id}/media", token, {"image_url": media[0], "caption": cap})["id"]
    else:
        kids = []
        for u in media:
            kids.append(graph("POST", f"{ig_id}/media", token, {"image_url": u, "is_carousel_item": "true"})["id"])
        for k in kids:
            wait_container(k, token)
        c = graph("POST", f"{ig_id}/media", token, {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": cap})["id"]
    wait_container(c, token)
    return graph("POST", f"{ig_id}/media_publish", token, {"creation_id": c})["id"]


# ---------- Facebook Page ----------
def post_fb(item, token, page_id):
    media = [f"{SITE}/{m}" for m in item["media"]]
    cap = item["caption"]
    if item["kind"] == "reel":
        st = graph("POST", f"{page_id}/video_reels", token, {"upload_phase": "start"})
        vid, up = st["video_id"], st["upload_url"]
        call("POST", up, None, {"Authorization": f"OAuth {token}", "file_url": media[0]})
        graph("POST", f"{page_id}/video_reels", token, {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED", "description": cap})
        for _ in range(POLL_TRIES):
            s = graph("GET", vid, token, {"fields": "status"}).get("status", {})
            vs = s.get("video_status")
            if vs in ("ready", "published"):
                return vid
            if vs == "error":
                raise RuntimeError(f"Facebook reel {vid} error: {json.dumps(s)[:300]}")
            time.sleep(POLL_SECONDS)
        raise RuntimeError(f"Facebook reel {vid} not ready in time")
    if item["kind"] == "image":
        return graph("POST", f"{page_id}/photos", token, {"url": media[0], "message": cap})["id"]
    ids = [graph("POST", f"{page_id}/photos", token, {"url": u, "published": "false"})["id"] for u in media]
    data = {"message": cap}
    for i, pid in enumerate(ids):
        data[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
    return graph("POST", f"{page_id}/feed", token, data)["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--verify", action="store_true", help="read-only: confirm the token, Page and Instagram account")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now")
    ap.add_argument("--allow-late", action="store_true")
    ap.add_argument("--only")
    a = ap.parse_args()

    if a.verify:
        token = os.environ.get("META_PAGE_TOKEN", "")
        page_id = os.environ.get("META_PAGE_ID", "")
        ig_id = os.environ.get("META_IG_ID", "")
        miss = [n for n, v in (("META_PAGE_TOKEN", token), ("META_PAGE_ID", page_id), ("META_IG_ID", ig_id)) if not v]
        if miss:
            sys.exit("Missing secrets: " + ", ".join(miss))
        ok = True
        try:
            pg = graph("GET", page_id, token, {"fields": "name,id"})
            print(f"Facebook Page OK: {pg.get('name')} ({pg.get('id')})")
        except Exception as e:
            ok = False
            print(f"Facebook Page FAILED: {e}")
        try:
            ig = graph("GET", ig_id, token, {"fields": "username,id"})
            print(f"Instagram OK: @{ig.get('username')} ({ig.get('id')})")
        except Exception as e:
            ok = False
            print(f"Instagram FAILED: {e}")
        sys.exit(0 if ok else 1)

    queue = json.load(open(os.path.join(HERE, "queue.json")))
    sp = os.path.join(HERE, "state.json")
    state = json.load(open(sp)) if os.path.exists(sp) else {"posted": {}}

    bad = 0
    ids = [q["id"] for q in queue]
    for q in queue:
        pr = problems(q)
        if ids.count(q["id"]) > 1:
            pr.append("duplicate id")
        if pr:
            bad += 1
            print(f"PROBLEM {q['id']}: " + "; ".join(pr))
    if a.check:
        print(f"{len(queue)} posts checked, {bad} with problems.")
        sys.exit(1 if bad else 0)

    now = datetime.strptime(a.now, "%Y-%m-%dT%H:%M").replace(tzinfo=PT) if a.now else datetime.now(PT)
    token = os.environ.get("META_PAGE_TOKEN", "")
    page_id = os.environ.get("META_PAGE_ID", "")
    ig_id = os.environ.get("META_IG_ID", "")

    todo = []
    for q in queue:
        if q["id"] in state["posted"] or (a.only and q["id"] not in a.only.split(",")):
            continue
        if problems(q):
            continue
        t = due_time(q)
        if t > now and not a.only:
            continue
        if now - t > MAX_LATE and not a.allow_late and not a.only:
            if q["id"] not in state.setdefault("skipped", []):
                print(f"SKIP {q['id']}: more than 24 hours overdue (was due {q['date']} {q['time']} PT)")
                state["skipped"].append(q["id"])
            continue
        todo.append(q)
    if not todo:
        print("Nothing due.")
        json.dump(state, open(sp, "w"), indent=1)
        return
    if a.dry_run:
        for q in todo:
            print(f"WOULD POST {q['id']} ({q['platform']} {q['kind']}, {len(q['media'])} files) due {q['date']} {q['time']} PT")
        return
    if not token or not page_id:
        sys.exit("META_PAGE_TOKEN and META_PAGE_ID are required.")

    failed = 0
    for q in todo:
        if q["platform"] == "ig" and not ig_id:
            print(f"SKIP {q['id']}: META_IG_ID not set")
            continue
        missing = [m for m in q["media"] if not url_ok(m)]
        if missing:
            print(f"WAIT {q['id']}: media not live yet at {SITE}/{missing[0]}")
            failed += 1
            continue
        try:
            pid = post_ig(q, token, ig_id) if q["platform"] == "ig" else post_fb(q, token, page_id)
        except Exception as e:
            print(f"FAILED {q['id']}: {e}")
            failed += 1
            continue
        state["posted"][q["id"]] = {"at": datetime.now(PT).isoformat(timespec="minutes"), "post_id": pid}
        json.dump(state, open(sp, "w"), indent=1)
        print(f"POSTED {q['id']} -> {pid}")
        time.sleep(2)
    json.dump(state, open(sp, "w"), indent=1)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
