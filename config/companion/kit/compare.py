#!/usr/bin/env python3
"""The web kit's comparison page (#5512): each kit part that has a web twin, the desktop's picture beside the web's, at a
phone's, a tablet's and a window's width, so a difference between the two shows at a glance.

    python3 config/companion/kit/compare.py [OUT]       (default /tmp/nightdrive-kit-compare)

prints the page's path (OUT/index.html), to open in a browser. Both sides draw specimen.json's content:
- the desktop's with the QML kit, Specimen.qml in Quickshell offscreen (no window on the desk);
- the web's with the twins over Companion's demo page (drive.mjs), in a headless Chromium.
It all runs in a throwaway home without the desktop's bus or display: the demo's server here, the user's fonts only
read (Quickshell needs the icon font). Needs qs, Chromium and Node.
"""
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "../../.."))
QS = os.path.join(REPO, "config/quickshell")
DEFAULT_OUT = "/tmp/nightdrive-kit-compare"
# The widths compared: a phone, a tablet upright, a desktop window (Companion's own break points: 600 phone, 720 drawer)
WIDTHS = [("phone", 390, 844), ("tablet", 820, 1180), ("window", 1280, 800)]
# The parts, as both sides name their pictures (desk-<part>.png, web-<part>.png), with the kit's names
PARTS = [("frame", "The whole: AppSidebar, AppPageHeader, AppButton, AppSearchField"),
         ("sidebar", "AppSidebar, AppNavRow, AppNavSection ↔ appframe.js .af-side"),
         ("head", "AppPageHeader ↔ appframe.js .af-head"),
         ("buttons", "AppButton (strong, plain, quiet) ↔ app.css .pill"),
         ("search", "AppSearchField ↔ floatsearch.js")]
MARK = ".kit-compare"   # in an OUT this made: only such a folder is emptied again
SCALE = "2"         # drive.mjs's deviceScaleFactor
CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)


def throwaway_env(home):
    """The environment for everything this starts: a home of its own, no bus, no display (AGENTS.md, #3816). The
    user's fonts are linked in read-only use, so the desktop's side has the icon font as on the desk."""
    fonts = os.path.expanduser("~/.local/share/fonts")
    os.makedirs(os.path.join(home, ".local/share"), exist_ok=True)
    if os.path.isdir(fonts):
        os.symlink(fonts, os.path.join(home, ".local/share/fonts"))
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "XDG_RUNTIME_DIR": home,
           "XDG_CONFIG_HOME": os.path.join(home, ".config"), "XDG_CACHE_HOME": os.path.join(home, ".cache"),
           "XDG_DATA_HOME": os.path.join(home, ".local/share"), "XDG_STATE_HOME": os.path.join(home, ".local/state"),
           "LANG": os.environ.get("LANG", "C.UTF-8"), "NO_COLOR": "1"}
    return env


def desk(env, tmp, out, w, h, data):
    """Specimen.qml at w x h: desk-*.png in out"""
    cfg = os.path.join(tmp, f"qml-{w}")
    os.makedirs(cfg)
    for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):
        os.symlink(os.path.join(QS, name), os.path.join(cfg, name))
    shutil.copy(os.path.join(HERE, "Specimen.qml"), os.path.join(cfg, "shell.qml"))
    e = dict(env, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=SCALE, KIT_W=str(w), KIT_H=str(h), KIT_OUT=out,
             KIT_DATA=json.dumps(data))
    p = subprocess.run(["qs", "-p", cfg], env=e, capture_output=True, text=True, timeout=60)
    if not os.path.exists(os.path.join(out, "desk-frame.png")):
        sys.exit(f"the desktop's side drew nothing at {w}:\n{p.stdout[-2000:]}{p.stderr[-2000:]}")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def web(env, tmp, port, out, w, h):
    """drive.mjs at w x h: web-*.png in out; returns what it saw ({part: drawn})"""
    cdp = free_port()
    profile = tempfile.mkdtemp(dir=tmp)
    browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                                f"--remote-debugging-port={cdp}", "about:blank"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p = subprocess.run(["node", os.path.join(HERE, "drive.mjs"), str(port), str(cdp), out, str(w), str(h),
                            os.path.join(HERE, "specimen.json")], env=env, capture_output=True, text=True, timeout=120)
    finally:
        browser.terminate()
        browser.wait(10)
    if p.returncode:
        sys.exit(f"the web's side failed at {w}: {p.stderr[-2000:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def prepare_out(out):
    """OUT made ready: a new or empty folder, or one this made before (its MARK), whose pictures are drawn anew.
    Anything else is refused, so a folder of the user's named by mistake loses nothing."""
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(os.path.join(out, MARK)):
        sys.exit(f"{out} has files compare.py didn't make: name a new or empty folder")
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, MARK), "w").close()
    for name, _, _ in WIDTHS:
        shutil.rmtree(os.path.join(out, name), ignore_errors=True)
        os.makedirs(os.path.join(out, name))


def missing(out):
    """The pictures a side didn't draw: every part is drawn at every width (the web's drawer opened for it)"""
    return [f"{n}/{side}-{part}.png" for n, _, _ in WIDTHS for part, _ in PARTS for side in ("desk", "web")
            if not os.path.exists(os.path.join(out, n, f"{side}-{part}.png"))]


def page(out, seen):
    """index.html: a row for each part, a pair of pictures (desktop, web) for each width"""
    head = "".join(f"<th colspan=2>{n} · {w} px</th>" for n, w, _ in WIDTHS)
    sub = "<th>Desktop (QML kit)</th><th>Web twin</th>" * len(WIDTHS)
    rows = []
    for part, what in PARTS:
        cells = []
        for n, _, _ in WIDTHS:
            for side in ("desk", "web"):
                f = f"{n}/{side}-{part}.png"
                cells.append(f'<td><a href="{f}"><img src="{f}" alt="{side} {part}"></a></td>'
                             if os.path.exists(os.path.join(out, f)) else "<td class=none>missing: not drawn</td>")
        rows.append(f"<tr><th class=part>{html.escape(what)}</th></tr><tr>{''.join(cells)}</tr>")
    narrow = ", ".join(n for n, _, _ in WIDTHS if seen.get(n, {}).get("narrow"))
    note = f"<p>The web's sidebar is a drawer at {narrow}: shown opened.</p>" if narrow else ""
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html><meta charset=utf-8><title>Kit ↔ web kit</title>
<style>body{{background:#111;color:#ccc;font:14px system-ui;margin:20px}} table{{border-collapse:collapse}}
th,td{{padding:6px;vertical-align:top;text-align:left}} th.part{{color:#e0bff2;padding-top:22px}}
img{{max-width:340px;height:auto;display:block;border:1px solid #333}} td.none{{color:#666}}</style>
<h1>The kit and its web twins</h1><p>config/companion/kit/README.md; drawn by compare.py from specimen.json.</p>{note}
<table><tr>{head}</tr><tr>{sub}</tr>{''.join(rows)}</table>""")


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUT)
    prepare_out(out)
    for tool in ("qs", "node"):
        if not shutil.which(tool):
            sys.exit(f"needs {tool}")
    if not CHROMIUM:
        sys.exit("needs Chromium")
    with open(os.path.join(HERE, "specimen.json"), encoding="utf-8") as f:
        data = json.load(f)
    with tempfile.TemporaryDirectory(prefix="kit-compare-") as tmp:
        home = os.path.join(tmp, "home")
        env = throwaway_env(home)
        # The demo's server in this process, with the throwaway home as its own (it reads none of the user's)
        os.environ.clear()
        os.environ.update(env)
        sys.path.insert(0, os.path.join(HERE, "../lib"))
        import server  # noqa: E402
        from http.server import ThreadingHTTPServer
        server.Handler.state = server.State(True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        server.Handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()
        seen = {}
        try:
            for name, w, h in WIDTHS:
                d = os.path.join(out, name)
                desk(env, tmp, d, w, h, data)
                seen[name] = web(env, tmp, server.Handler.port, d, w, h)
        finally:
            httpd.shutdown()
            time.sleep(0.2)
    page(out, seen)
    print(os.path.join(out, "index.html"))
    lost = missing(out)
    if lost:
        sys.exit("not drawn (a part renamed or broken on that side): " + ", ".join(lost))


if __name__ == "__main__":
    main()
