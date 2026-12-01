#!/usr/bin/env python3
"""Competitor & news watcher.

Pulls public RSS feeds (Fox News, ABC News, Google News searches that cover
Instagram / TikTok / X mentions) plus, optionally, recent X posts via the
official X API, filters for the people you watch, drops items already seen,
and writes a Markdown digest.

Standard library only. Usage:
    python3 watcher/watch.py                 # writes watcher/digests/YYYY-MM-DD.md
    python3 watcher/watch.py --stdout        # print digest instead
    X_BEARER_TOKEN=... python3 watcher/watch.py   # also pull X posts
"""
import argparse, datetime as dt, email.utils, html, json, os, re, sys
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config.json")
SEEN = os.path.join(HERE, "seen.json")
UA = {"User-Agent": "news-watcher/1.0"}


def fetch(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gnews(query):
    q = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def parse_rss(data, source):
    items = []
    root = ET.fromstring(data)
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        desc = re.sub(r"<[^>]+>", "", html.unescape(it.findtext("description") or ""))
        pub = it.findtext("pubDate")
        try:
            when = email.utils.parsedate_to_datetime(pub) if pub else None
        except Exception:
            when = None
        items.append({"title": title, "link": link, "summary": desc.strip()[:280],
                      "source": source, "published": when.isoformat() if when else ""})
    return items


def x_posts(handle, token):
    """Recent posts from one account via X API v2 (needs a paid-tier bearer token)."""
    h = {"Authorization": f"Bearer {token}"}
    user = json.loads(fetch(f"https://api.twitter.com/2/users/by/username/{handle}", h))
    uid = user["data"]["id"]
    tl = json.loads(fetch(
        f"https://api.twitter.com/2/users/{uid}/tweets?max_results=10&tweet.fields=created_at", h))
    return [{"title": t["text"][:140], "link": f"https://x.com/{handle}/status/{t['id']}",
             "summary": t["text"], "source": f"X @{handle}",
             "published": t.get("created_at", "")} for t in tl.get("data", [])]


def matches(item, terms):
    text = f"{item['title']} {item['summary']}".lower()
    return any(t.lower() in text for t in terms)


def collect(cfg):
    results, errors = {}, []
    for person in cfg["people"]:
        name, terms = person["name"], person.get("terms", [person["name"]])
        found = []
        # 1) General news about the person
        feeds = [(gnews(f'"{name}"'), "Google News")]
        # 2) Social media mentions indexed by Google News
        social = " OR ".join(f"site:{s}" for s in cfg.get("social_sites", []))
        if social:
            feeds.append((gnews(f'"{name}" ({social})'), "Social (via Google News)"))
        for url, src in feeds:
            try:
                found += [i for i in parse_rss(fetch(url), src) if matches(i, terms)]
            except Exception as e:
                errors.append(f"{name} / {src}: {e}")
        # 3) Outlet feeds filtered to this person
        for outlet in cfg.get("outlets", []):
            try:
                found += [i for i in parse_rss(fetch(outlet["rss"]), outlet["name"])
                          if matches(i, terms)]
            except Exception as e:
                errors.append(f"{outlet['name']}: {e}")
        # 4) Direct X posts (optional)
        token = os.environ.get("X_BEARER_TOKEN")
        if token and person.get("x_handle"):
            try:
                found += x_posts(person["x_handle"], token)
            except Exception as e:
                errors.append(f"X @{person['x_handle']}: {e}")
        results[name] = found
    return results, errors


def dedupe(results, seen):
    fresh = {}
    for name, items in results.items():
        keep, links = [], set()
        for i in items:
            key = i["link"] or i["title"]
            if key in seen or key in links:
                continue
            links.add(key)
            keep.append(i)
        keep.sort(key=lambda i: i["published"], reverse=True)
        fresh[name] = keep
    return fresh


def render(results, errors, limit):
    today = dt.date.today().isoformat()
    out = [f"# Watch digest — {today}\n"]
    for name, items in results.items():
        out.append(f"## {name} ({len(items)} new)\n")
        if not items:
            out.append("_Nothing new._\n")
        for i in items[:limit]:
            date = i["published"][:10]
            out.append(f"- **[{i['title']}]({i['link']})** — {i['source']} {date}")
        out.append("")
    if errors:
        out.append("## Fetch errors\n" + "\n".join(f"- {e}" for e in errors))
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stdout", action="store_true")
    ap.add_argument("--fixture", help="RSS file to use instead of the network (testing)")
    args = ap.parse_args()

    cfg = json.load(open(CONFIG))
    seen = set(json.load(open(SEEN))) if os.path.exists(SEEN) else set()

    if args.fixture:
        global fetch
        data = open(args.fixture, "rb").read()
        fetch = lambda *a, **k: data

    results, errors = collect(cfg)
    results = dedupe(results, seen)
    md = render(results, errors, cfg.get("max_items_per_person", 15))

    if args.stdout:
        sys.stdout.write(md)
    else:
        os.makedirs(os.path.join(HERE, "digests"), exist_ok=True)
        path = os.path.join(HERE, "digests", f"{dt.date.today()}.md")
        open(path, "w").write(md)
        print(path)
        for items in results.values():
            seen.update(i["link"] or i["title"] for i in items)
        json.dump(sorted(seen)[-5000:], open(SEEN, "w"))


if __name__ == "__main__":
    main()
