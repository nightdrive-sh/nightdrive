"""Reader's and Inbox's part of demo-home.py's made-up home (#5595): Alex Rivera's feeds and the messages their Claude
sessions and apps left, nothing of anyone's.

The README pictures (testwin at 1200x780, scale 2, then resized to 1600x1040):
  Reader, Inbox   testwin --fill HOME -- qs -p plugins/<app>/app
  Text            testwin --keep --fill HOME, then `testwin ipc NAME call text open` with Documents/Cabin packing
                  list.txt, Documents/Budget 2027.csv and Projects/website/deploy.sh under testwin's home/ (its --json)
  Home            not from here: plugins/home/fakehouse.py HOME2 serves a made-up Home Assistant, then testwin --fill HOME2

Reader's pictures are crops of the repo's wallpapers, kept in the home given (.cache/reader/demo) and named by their
full path, as Reader names a story's picture: testwin --fill copies the home, and the copy's stories still find them
in the folder demo-home.py filled. Inbox's messages are left by `nightdrive inbox post` itself with this home as HOME
and an empty runtime folder, so nothing reaches the desktop's bus; their sender, host and times are then set by hand,
as a session or an app would have left them over a few days.
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

FEEDS = [("https://news.example.com/feed", "Northern Review"), ("https://design.example.org/rss", "Field Notes"),
         ("https://climbing.example.net/atom", "Approach"), ("https://food.example.com/feed", "Long Table")]

# feed, hours ago, title, summary, (wallpaper, crop, hue) or None
STORIES = [
    (0, 2, "The night trains are back, and they are full",
     "Sleeper services between the capitals sold out their first winter. Operators now face a harder question: where "
     "to find the carriages.", ("night-waves", "1600x900+1500+500", 100)),
    (1, 3, "Why the best interfaces feel quiet",
     "A designer's notes on removing things: fewer colours, fewer borders, and a keyboard that does more.",
     ("nightdrive", "1600x900+1700+100", 110)),
    (2, 5, "A winter week in the fells, on skis and in silence",
     "Hut to hut across the national park, with a stove, a map and very short days.",
     ("nightdrive", "1600x900+600+600", 80)),
    (0, 7, "City libraries lend more than books this year",
     "Sewing machines, synthesizers and snowshoes: the lending lists grew longer than the waiting lists.", None),
    (3, 9, "Rye, slowly: a sourdough that takes three days",
     "The recipe is short. The waiting is the hard part, and the part that makes the bread.",
     ("night-waves", "1600x900+300+300", 125)),
    (1, 12, "Typefaces for small screens, tested on real people",
     "Twelve fonts, three sizes, sixty readers: what made the difference was the spacing, not the shapes.", None),
    (0, 20, "Harbour wind farm passes its first winter",
     "The turbines ran through two storms and a week of ice. The engineers expected worse.",
     ("night-waves", "1600x900+2000+200", 90)),
    (2, 26, "Learning to read avalanche reports", "Five levels, three questions and one rule: turn back early.", None),
    (3, 30, "The soup our grandmothers made on Mondays",
     "Leftovers, a pot and an hour. Six readers send their family's version.", None),
    (1, 40, "Colour at night: designing dark themes that rest the eyes",
     "Not black, not grey: a deep violet keeps contrast soft and the accent colours bright.",
     ("nightdrive", "1600x900+1200+300", 135)),
    (0, 46, "Ferries add an evening crossing for the islands",
     "The summer timetable starts in May, with a late boat on Fridays.", None),
    (2, 52, "Crampons, explained", "Ten points or twelve, steel or aluminium, and when you need them at all.", None),
]

BODY = ("{summary}\n\nThe first paragraph of the story goes on here, set as Reader sets every article: a large serif in "
        "columns, a page at a time. Nothing in it is real; it is here so the picture has text in it.")


def reader(home, now=None):
    now = int(now or dt.datetime.now().timestamp())
    pics = home / ".cache/reader/demo"
    pics.mkdir(parents=True, exist_ok=True)
    feeds, items = [], {}
    for url, title in FEEDS:
        feeds.append({"url": url, "title": title})
    for n, (f, hours, title, summary, pic) in enumerate(STORIES):
        url = FEEDS[f][0]
        fid = hashlib.sha1(url.encode()).hexdigest()[:10]
        iid = hashlib.sha1(f"{fid}\n{n}".encode()).hexdigest()[:16]
        image = None
        if pic and shutil.which("magick"):
            wall, geo, hue = pic
            path = pics / f"story{n}.jpg"
            subprocess.run(["magick", str(REPO / f"wallpapers/{wall}.jpg"), "-crop", geo, "+repage",
                            "-modulate", f"100,100,{hue}", "-resize", "1200x", str(path)], check=True)
            image = {"path": str(path), "w": 1200, "h": 675, "url": ""}
        items[iid] = {"id": iid, "feed": fid, "title": title, "link": f"{url.rsplit('/', 1)[0]}/{n}",
                      "author": "", "published": now - hours * 3600, "fetched": now, "summary": summary,
                      "image": image, "words": 0, "partial": True}
    for rel, data in ((".config/reader/feeds.json", {"feeds": feeds}), (".local/share/reader/items.json", items),
                      (".local/share/reader/state.json", {"read": {}, "saved": {}, "later": {}, "opens": {}}),
                      # fetched just now: Reader doesn't try the made-up addresses as soon as it opens
                      (".local/share/reader/feeds-state.json",
                       {hashlib.sha1(u.encode()).hexdigest()[:10]: {"fetched": now} for u, _ in FEEDS})):
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data))


def claude(task, title, project):
    """A Claude session's sender, as sender.py finds one; the id made up from the task"""
    sid = hashlib.md5(str(task).encode()).hexdigest()
    return {"kind": "claude", "session": f"{sid[:8]}-{sid[8:12]}-{sid[12:16]}-{sid[16:20]}-{sid[20:]}",
            "name": f"#{task} {title}", "dir": f"/home/alex/Projects/{project}", "project": project,
            "account": "default"}


# hours ago, read, sender, title, body, attachments (wallpaper, crop, hue), actions (an open's path from the home: it
# must exist, and is then shown as Alex's), task
MESSAGES = [
    (0.3, False, claude(42, "Website header", "website"), "Two header backgrounds to choose from",
     "Both are 2400 px wide and under 300 KB. Header A keeps the waves behind the title; header B is calmer and leaves more "
     "room for the menu.\n\n- The title stays white on both, contrast 9:1\n- On a phone the crop keeps the middle",
     [("night-waves", "1600x1000+1600+400", 100), ("nightdrive", "1600x1000+1500+200", 115)],
     [("open", "Open the project", "Projects/website"), ("try", "Try", "42"),
      ("land", "Land", "42")], "42"),
    (2, False, {"kind": "app", "app": "Recorder"}, "Team retro notes is transcribed",
     "4 minutes 12 seconds, in English. Ready to read beside the recording.", [],
     [("open", "Open the transcript", "Recordings/Team retro notes.txt")], None),
    (5, True, claude(38, "Budget app: CSV import", "budget"), "CSV import reads the bank's export",
     "Dates, amounts with a comma and the payee's name all come through. 214 rows from November, none lost.", [],
     [("task", "Open the task", "38")], "38"),
    (20, True, claude(40, "Lisbon trip", "notes"), "Lisbon's plan is in your note",
     "Tram 28 early, dinner in Alfama and Belém on Sunday, with the opening hours beside each.", [],
     [("open", "Open the note", "Notes/Lisbon.md")], "40"),
    (28, True, {"kind": "app", "app": "Backup"}, "Backup finished",
     "1 240 files changed since Sunday. Everything is on the external disk.", [], [], None),
]


def inbox(home, now=None):
    now = now or dt.datetime.now().astimezone()
    run = home / ".run-demo"     # an empty runtime folder: the post's signal finds no bus
    run.mkdir(exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "XDG_RUNTIME_DIR": str(run),
           "XDG_DATA_HOME": str(home / ".local/share"), "XDG_CONFIG_HOME": str(home / ".config")}
    att = home / "tmp-attach"
    att.mkdir(exist_ok=True)
    root = home / ".local/share/nightdrive/inbox"
    for hours, read, sender, title, body, pics, actions, task in reversed(MESSAGES):
        cmd = ["python3", str(REPO / "config/inbox/cli.py"), "post", "--json", title, "--body", body,
               "--app", "Demo", "--dir", str(home)]
        for i, (wall, geo, hue) in enumerate(pics):
            p = att / f"header-{'ab'[i]}.jpg"
            subprocess.run(["magick", str(REPO / f"wallpapers/{wall}.jpg"), "-crop", geo, "+repage",
                            "-modulate", f"100,100,{hue}", "-resize", "1200x", str(p)], check=True)
            cmd += ["--attach", str(p)]
        for kind, label, value in actions:
            cmd += ["--action", kind, label, value]
        out = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
        mid = json.loads(out.stdout)["id"]
        f = root / mid / "message.json"
        m = json.loads(f.read_text())
        at = (now - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
        for a in m.get("actions", []):
            if "path" in a:
                a["path"] = a["path"].replace(str(home), "/home/alex", 1)
        m.update({"from": sender, "host": "desk", "task": task, "at": at, "updated": at, "read": at if read else None})
        f.write_text(json.dumps(m, ensure_ascii=False))
    shutil.rmtree(att)
    shutil.rmtree(run)
