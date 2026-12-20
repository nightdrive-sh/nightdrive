#!/usr/bin/env python3
"""turnframes.py: how smooth Reader's page turn is in a big window, measured in a test window (#5535).

Reader opens in `nightdrive testwin` at the size given (the default is a 4K screen's tall window at scale 1.2, as the
turn was seen to stutter there), on made-up data: 150 stories with big pictures, each with a long text, and a magazine
(a PDF of those pictures). In each view (the front page, an article, the magazine) it turns the page over IPC and reads
Qt's own timing of every frame (QSG_RENDER_TIMING) inside the turn's motion: the GUI thread's work (animations,
polish) and the render thread's (sync, render). Past 16.7 ms a frame misses a 60 Hz screen's refresh.

The test screen runs at 30 Hz, so its frame rate says little: the work in each frame is what tells.

  plugins/reader/dev/turnframes.py [--views front,article,pdf] [--turns 12] [--size 1581x1704] [--scale 1.2]
                                   [--data DIR]

--data keeps the made-up data in DIR (and uses it again next time): the pictures take a while to make.
Needs ImageMagick (magick) and Hyprland's test screens; run it from the checkout to measure.
"""
import argparse
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
NIGHTDRIVE = os.path.join(REPO, "bin", "nightdrive")
APP = os.path.join(REPO, "plugins", "reader", "app")
PICTURES = 150
BUDGET_MS = 16.7            # a 60 Hz screen's frame
MOTION_S = 0.35             # the turn (Front 320 ms, Pages and PdfView 300 ms) and a frame, from its first frame
# How each view is reached over Reader's IPC: the magazine is source 10 (New, Read later, Saved, six feeds, Books)
VIEWS = {"front": [], "article": [["openStory", "0"]], "pdf": [["source", "10"], ["openBook", "0"]]}
WORDS = ("harbour market winter council river engine paper season city light archive signal garden bridge museum "
         "island election storm library vaccine orbit studio coast forest railway budget festival language summit "
         "factory").split()


def words(rnd, n):
    return " ".join(rnd.choice(WORDS) for _ in range(n))


def make_data(d):
    """Laid out as a home for testwin --fill: Reader's feeds, stories and texts, the pictures beside them."""
    imgs = os.path.join(d, "pictures")
    os.makedirs(imgs, exist_ok=True)
    todo = [i for i in range(1, PICTURES + 1) if not os.path.exists(os.path.join(imgs, "p%d.jpg" % i))]

    def picture(i):     # a photo's detail and size: plasma made small and blown up, as it is quicker
        subprocess.run(["magick", "-size", "800x450", "-seed", str(i), "plasma:fractal", "-resize", "1600x900",
                        "-quality", "85", os.path.join(imgs, "p%d.jpg" % i)], check=True)
    if todo:
        print("making %d pictures…" % len(todo), file=sys.stderr)
        with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
            list(pool.map(picture, todo))
    home = os.path.join(d, "home")
    rnd = random.Random(5535)
    feeds = [{"url": "http://127.0.0.1:9/feed%d" % i, "title": "Daily %s" % WORDS[i].title()} for i in range(6)]
    items, now = {}, int(time.time())
    content = os.path.join(home, ".local/share/reader/content")
    os.makedirs(content, exist_ok=True)
    os.makedirs(os.path.join(home, ".config/reader"), exist_ok=True)
    for n in range(PICTURES):
        f = feeds[n % 6]
        iid = hashlib.sha1(("%s\n%d" % (f["url"], n)).encode()).hexdigest()[:16]
        items[iid] = {"id": iid, "feed": hashlib.sha1(f["url"].encode()).hexdigest()[:10],
                      "title": words(rnd, rnd.randint(5, 13)).capitalize(), "link": "http://127.0.0.1:9/a%d" % n,
                      "author": "A. Writer", "published": now - n * 1800, "fetched": now,
                      "summary": words(rnd, rnd.randint(25, 60)).capitalize() + ".",
                      "image": {"path": "%s/p%d.jpg" % (imgs, n + 1), "w": 1600, "h": 900, "url": ""}}
        blocks = []
        for k in range(48):     # a long feature: paragraphs, a heading now and then, a picture every twelve
            if k % 12 == 6:
                blocks.append({"t": "img", "src": "", "path": "%s/p%d.jpg" % (imgs, (n + k) % PICTURES + 1),
                               "iw": 1600, "ih": 900, "cap": words(rnd, 12).capitalize()})
            elif k % 9 == 8:
                blocks.append({"t": "h", "h": words(rnd, 5).capitalize()})
            else:
                blocks.append({"t": "p", "h": words(rnd, rnd.randint(60, 140)).capitalize() + "."})
        with open(os.path.join(content, iid + ".json"), "w") as fh:
            json.dump({"blocks": blocks, "source": "feed", "imaged": True, "deduped": True}, fh)
    for path, data in ((".config/reader/feeds.json", {"feeds": feeds}), (".local/share/reader/items.json", items),
                       (".local/share/reader/state.json", {"read": {}, "saved": {}, "later": {}, "opens": {}})):
        with open(os.path.join(home, path), "w") as fh:
            json.dump(data, fh)
    mags = os.path.join(home, "Documents/Books/Magazines")
    pdf = os.path.join(mags, "Test-Magazine.pdf")
    if not os.path.exists(pdf):
        os.makedirs(mags, exist_ok=True)
        subprocess.run(["magick"] + [os.path.join(imgs, "p%d.jpg" % i) for i in range(1, 25)] +
                       ["-resize", "2480x3508!", "-density", "300", "-quality", "80", pdf], check=True)
    return home


def nd(*args, **kw):
    return subprocess.run([NIGHTDRIVE, *args], capture_output=True, text=True, **kw)


def frames(lines, t0):
    """(GUI ms, render ms) of each frame logged within the turn's motion."""
    gui, ren, first = [], [], None
    for line in lines:
        m = re.match(r"\S+ (\d\d:\d\d:\d\d\.\d+)", line)
        g = re.search(r"polish=(\d+) ms, .*animations=(\d+)", line)
        r = re.search(r"sync=(\d+), render=(\d+), swap=", line)
        if not m or not (g or r):
            continue
        dt = (datetime.datetime.strptime(m.group(1), "%H:%M:%S.%f") - t0).total_seconds()
        # The window rests between turns, so its first frame after the call is the turn's: from there the motion
        # (and not the pages made once it rests, which no one sees moving)
        if dt >= 0 and first is None:
            first = dt
        if first is None or not first <= dt <= first + MOTION_S:
            continue
        if g:
            gui.append(int(g.group(1)) + int(g.group(2)))
        if r:
            ren.append(int(r.group(1)) + int(r.group(2)))
    return gui, ren


def measure(view, home, args):
    env = dict(os.environ, QSG_RENDER_TIMING="1")
    got = nd("testwin", "--size", args.size, "--scale", args.scale, "--fill", home, "--keep", "--json", "--wait", "5",
             "--", "qs", "-p", APP, env=env)
    try:
        win = json.loads(got.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        sys.exit("testwin: " + (got.stderr or got.stdout).strip())
    name = win["output"]
    try:
        logs = [os.path.join(r, "log.log") for r, _, fs in os.walk(os.path.join(win["home"], "run", "quickshell"))
                if "log.log" in fs]
        log = logs[0]
        for call in VIEWS[view]:
            nd("testwin", "ipc", name, "call", "reader", *call)
            time.sleep(2)
        time.sleep(8 if view == "pdf" else 2)        # a magazine's pages are drawn (pdftoppm) a moment
        shown = json.loads(nd("testwin", "ipc", name, "call", "reader", "shown").stdout or "{}")
        rows = []
        for i in range(args.turns):
            d = 1 if i < args.turns * 3 // 4 else -1      # on, then back over pages made already
            with open(log) as fh:
                start = len(fh.readlines())
            t0 = datetime.datetime.strptime(datetime.datetime.now().strftime("%H:%M:%S.%f"), "%H:%M:%S.%f")
            nd("testwin", "ipc", name, "call", "reader", "turn", str(d))
            time.sleep(1.2)
            with open(log) as fh:
                gui, ren = frames(fh.readlines()[start:], t0)
            if gui or ren:      # nothing moved: the last page, or an article that ran out
                rows.append((len(ren), sum(1 for v in gui + ren if v > BUDGET_MS), max(gui or [0]), max(ren or [0])))
        return shown, rows
    finally:
        nd("testwin", "close", name)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--views", default="front,article,pdf")
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--size", default="1581x1704")
    ap.add_argument("--scale", default="1.2")
    ap.add_argument("--data")
    args = ap.parse_args()
    d = args.data or tempfile.mkdtemp(prefix="reader-turnframes-")
    home = make_data(d)
    for view in args.views.split(","):
        shown, rows = measure(view, home, args)
        over = sum(r[1] for r in rows)
        print("%-8s %2d turns, %3d frames, %d over %.1f ms, GUI max %d ms, render max %d ms  (%s)" % (
            view, len(rows), sum(r[0] for r in rows), over, BUDGET_MS, max([r[2] for r in rows] or [0]),
            max([r[3] for r in rows] or [0]), shown.get("book") or shown.get("source", "?")))
    if not args.data:
        print("data in " + d + " (--data to keep using it)", file=sys.stderr)


if __name__ == "__main__":
    main()
