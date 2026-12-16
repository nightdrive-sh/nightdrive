#!/usr/bin/env python3
"""Studio's window measured while it plays (#5317): the engine's bench song (`nightstudio-engine bench --save`, twelve
tracks) opened in a test window out of sight (`nightdrive testwin`, its engine on STUDIO_AUDIO=null: no sound), played,
and for SECS (10) each: its frames (how often it draws and what each costs, from Qt's own render-loop log), its CPU and
the messages to and from the engine; first on the first track, then with the track of the most notes picked. Then a
knob turned 200 steps on that track, as a drag does: the window's time an edit and the bytes sent for it.

    plugins/studio/bench_window.py [SECS] [--json]

For comparing a change to the window with before: engine/docs/performance.md has the numbers it was made with."""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "app")
BUILT = os.path.join(HERE, "engine", "target", "release", "nightstudio-engine")
INSTALLED = os.path.expanduser("~/.local/bin/nightstudio-engine")
# Qt's render loop logs each frame: what the GUI thread spent (polish, animations) and the render thread (sync, render)
LOG_RULES = "qt.scenegraph.time.renderloop.debug=true"
GUI = re.compile(r"Frame prepared, polish=(\d+) ms")
RENDER = re.compile(r"frame rendered in \d+ms, sync=(\d+), render=(\d+)")
EDITS = 200


def testwin(*args):
    return subprocess.run(["nightdrive", "testwin", *args], capture_output=True, text=True, check=True).stdout.strip()


def ipc(name, fn, *args):
    return testwin("ipc", name, "call", "studio", fn, *[str(a) for a in args])


def cpu_ticks(pid):
    with open(f"/proc/{pid}/stat") as f:
        rest = f.read().rsplit(")", 1)[1].split()
    return int(rest[11]) + int(rest[12])


def spread(values):
    if not values:
        return {"avg": 0, "p99": 0, "worst": 0}
    v = sorted(values)
    return {"avg": sum(v) / len(v), "p99": v[min(len(v) - 1, int(len(v) * 0.99))], "worst": v[-1]}


def measure(name, pid, log, secs):
    """SECS of playing: the window's frames and messages (FramePerf.qml), the frames' cost from the log, its CPU"""
    start = os.path.getsize(log)
    ipc(name, "perfStart")
    t0, c0 = time.monotonic(), cpu_ticks(pid)
    time.sleep(secs)
    wall, c1 = time.monotonic() - t0, cpu_ticks(pid)
    out = json.loads(ipc(name, "perfStop"))
    with open(log, errors="replace") as f:
        f.seek(start)
        text = f.read()
    gui = [int(m.group(1)) for m in GUI.finditer(text)]
    render = [int(a) + int(b) for a, b in RENDER.findall(text)]
    out["cpuPercent"] = (c1 - c0) / os.sysconf("SC_CLK_TCK") / wall * 100
    out["polishMs"] = spread(gui)
    out["renderMs"] = spread(render)
    return out


def main():
    as_json = "--json" in sys.argv
    nums = [a for a in sys.argv[1:] if not a.startswith("-")]
    secs = float(nums[0]) if nums else 10.0
    engine = BUILT if os.path.exists(BUILT) else INSTALLED
    tmp = tempfile.mkdtemp(prefix="studio-bench-window-")
    songs = os.path.join(tmp, "fill", "Music", "Studio")
    os.makedirs(songs)
    subprocess.run([engine, "bench", "--save", os.path.join(songs, "Heavy.studio")], check=True)
    win = json.loads(testwin("--keep", "--json", "--size", "1400x900", "--fill", os.path.join(tmp, "fill"), "--",
                             "env", "STUDIO_AUDIO=null", f"STUDIO_ENGINE={engine}",
                             "qs", "--log-rules", LOG_RULES, "-p", APP))
    name, pid = win["output"], win["pid"]
    try:
        logs = glob.glob(os.path.join(win["home"], "run", "quickshell", "by-id", "*", "log.log"))
        if not logs:
            sys.exit("bench_window: no log of the window's")
        log = logs[0]
        time.sleep(3)
        ipc(name, "play")
        time.sleep(1)
        result = {"secs": secs, "playing": measure(name, pid, log, secs)}
        # The track of the most notes, picked as ↓ does
        song = json.loads(ipc(name, "song"))
        most = max(range(len(song["tracks"])), key=lambda i: len(song["tracks"][i]["notes"]))
        for _ in range(most):
            testwin("keys", name, "Down")
        time.sleep(1)
        result["manyNotes"] = {"track": song["tracks"][most]["name"], "notes": len(song["tracks"][most]["notes"]),
                               **measure(name, pid, log, secs)}
        result["knob"] = json.loads(ipc(name, "perfEdits", EDITS))
        ipc(name, "stop")
    finally:
        testwin("close", name)
    if as_json:
        print(json.dumps(result))
        return
    print(f"Studio's window playing the bench song (Heavy, 12 tracks) for {secs:.0f} s, on a test screen")
    for key, title in (("playing", "playing"), ("manyNotes", "the track of the most notes picked")):
        r = result[key]
        print(f"{title}: {r['fps']:.1f} frames/s, between them avg {r['avgMs']:.1f} ms, worst {r['worstMs']:.0f} ms "
              f"(over 50 ms: {r['over50']}); a frame's sync + render avg {r['renderMs']['avg']:.2f} ms, worst "
              f"{r['renderMs']['worst']} ms, polish worst {r['polishMs']['worst']} ms; qs CPU {r['cpuPercent']:.1f} %; "
              f"from the engine {r['fromEngine']:.1f}/s ({r['fromEngineBytes']:.0f} B/s), to it {r['toEngine']:.1f}/s")
    k = result["knob"]
    print(f"a knob turned on {result['manyNotes']['track']} ({result['manyNotes']['notes']} notes): "
          f"{k['msPerEdit']:.2f} ms of the window's time a step, {k['bytesPerEdit']:.0f} bytes to the engine")


if __name__ == "__main__":
    main()
