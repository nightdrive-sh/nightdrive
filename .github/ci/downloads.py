#!/usr/bin/env python3
"""Whether every download Nightdrive pins is still there (#6181): Lan Mouse was pinned to a build upstream deleted,
and each new install failed with a 404 nobody saw. Asks for headers only, so nothing is downloaded or checked against
its sha256. Run weekly and when a pin changes by .github/workflows/downloads.yml.

  downloads.py          asks for each, prints those that don't answer 200, and exits 1 if there are any
  downloads.py --list   only prints the addresses

A new pinned download goes in SOURCES: downloads_test.py fails while a file with a sha256 in it isn't there.
"""
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TRIES = 3
PAUSE = 10          # seconds between tries: a server's bad moment isn't a missing file
TIMEOUT = 30
HF = "https://huggingface.co"


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def conf(path):
    """A release.conf's key=value lines"""
    return dict(re.findall(r"(?m)^(\w+)=(.*)$", read(path)))


def lan_mouse(path):
    c, repo = conf(path), "feschber/lan-mouse"
    return [f"https://github.com/{repo}/releases/download/{c['tag']}/lan-mouse-linux-{a}" for a in ("x86_64", "arm64")] + [
        f"https://raw.githubusercontent.com/{repo}/{c['commit']}/lan-mouse-gtk/resources/de.feschber.LanMouse.svg"]


def ferry(path):
    base = f"https://github.com/nightdrive-sh/ferry/releases/download/{conf(path)['tag']}/"
    return [base + f for f in ("SHA256SUMS", "SHA256SUMS.sig", "install.sh", "ferry-linux.tar.gz")]


def setup_user(path):
    text = read(path)
    blesh = re.search(r"(?m)^BLESH_REF=([0-9a-f]{40})", text).group(1)
    return re.findall(r"(?m)^\w+_URL=(https://\S+)", text) + [f"https://github.com/akinomyoga/ble.sh/commit/{blesh}"]


def containerfile(path):
    return re.findall(r"https://\S+/releases/download/\S+", read(path))


def images(path):
    return [i["url"] for arch in json.loads(read(path)).values() for i in arch]


def engines(path):
    out = []
    for e in json.loads(read(path)).values():
        out += [p["url"] for p in e.get("pairs", {}).values()] + [e["base"] + f for f in e.get("files", {})]
    return out


def soundfont(path):
    text = read(path)
    commit = re.search(r'(?m)^COMMIT = "([0-9a-f]{40})"', text).group(1)
    base = re.search(r'(?m)^BASE = f"([^"]+)"', text).group(1).replace("{COMMIT}", commit)
    return [base + f for f in re.findall(r'"url": f"\{BASE\}([^"]+)"', text)]


def wheels(path):
    """Python packages pinned for pip, all of them for any machine"""
    old = ("pytz", "six")       # made for Python 2 too, which their files' names say
    return [f"https://files.pythonhosted.org/packages/{tag}/{name[0]}/{name}/{name.replace('-', '_')}-{version}-{tag}-none-any.whl"
            for name, version in re.findall(r"(?m)^([a-z0-9-]+)==(\S+) --hash=", read(path)) for tag in ["py2.py3" if name in old else "py3"]]


def models(path):
    """Where Voxtype fetches the models models.sh checks"""
    repo = {"PARAKEET": "istupakov/parakeet-tdt-0.6b-v3-onnx", "PARAKEET_INT8": "istupakov/parakeet-tdt-0.6b-v3-onnx",
            "WHISPER": "ggerganov/whisper.cpp"}
    return [f"{HF}/{repo[name]}/resolve/main/{f}" for name, body in re.findall(r"(?ms)^([A-Z_0-9]+)=\(([^)]*)\)", read(path))
            if name in repo for f in re.findall(r"(\S+)=[0-9a-f]{64}", body)]


SOURCES = {
    "config/sandbox/Containerfile": containerfile,
    "plugins/accurate-dictation/models.sh": models,
    "plugins/ferry/release.conf": ferry,
    "plugins/garage/share/images.json": images,
    "plugins/lan-mouse/release.conf": lan_mouse,
    "plugins/photos/lib/icloud/requirements.txt": wheels,
    "plugins/studio/soundfont_get.py": soundfont,
    "plugins/translate/lib/engines.json": engines,
    "setup-user.sh": setup_user,
}


def ask(url, opener=urllib.request.urlopen, pause=PAUSE):
    """None when the address answers 200, else what it said. A 404 or 410 is final; anything else is tried again."""
    why = ""
    for n in range(TRIES):
        if n:
            time.sleep(pause)
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "curl/8"})
            with opener(req, timeout=TIMEOUT) as r:
                if r.status == 200:
                    return None
                why = str(r.status)
        except urllib.error.HTTPError as e:
            why = str(e.code)
            if e.code in (404, 410):
                break
        except OSError as e:
            why = str(getattr(e, "reason", e))
    return why


def main(argv):
    where = {}
    for path, urls in SOURCES.items():
        for url in urls(path):
            where.setdefault(url, []).append(path)
    if "--list" in argv:
        print("\n".join(where))
        return 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        bad = [(u, why) for u, why in zip(where, pool.map(ask, where)) if why]
    for url, why in bad:
        print(f"{', '.join(where[url])}: {why}: {url}")
    print(f"{len(where)} pinned downloads, {len(bad)} not there")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
