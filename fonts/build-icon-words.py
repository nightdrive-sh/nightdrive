#!/usr/bin/env python3
"""Builds config/quickshell/icon-words.json: each Lucide icon of the font once, with its search words, for an icon
picker's search (Tasks' project look, #4814).

Icons.qml has ~2150 names for ~1890 glyphs: Lucide keeps an old name as an alias of the new one (album and
square-bookmark). A picker shows each glyph once, under the name Lucide's own tags.json uses (the canonical one), and
the aliases' names go into its words, so a search for the old name still finds it. The words are Lucide's tags
(English: "ship" finds anchor and sailboat too), lowercased.

    python3 fonts/build-icon-words.py                   # fetches lucide-static's tags.json of Icons.qml's version
    python3 fonts/build-icon-words.py --tags FILE       # or reads one already here

Run it whenever Icons.qml is regenerated for a new font; icon_words_test.py fails until it is.
"""
import argparse
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "config/quickshell/Icons.qml"
OUT = ROOT / "config/quickshell/icon-words.json"


def font_icons(src):
    """{code point: [names]} from Icons.qml's map, in its order, and the lucide-static version its header names"""
    version = re.search(r"lucide-static (\d+\.\d+\.\d+)", src)
    by = {}
    for name, code in re.findall(r'^\s*"([a-z0-9-]+)": (\d+),?$', src, re.M):
        by.setdefault(int(code), []).append(name)
    return by, version.group(1) if version else ""


def fetch_tags(version):
    url = f"https://registry.npmjs.org/lucide-static/-/lucide-static-{version}.tgz"
    with urllib.request.urlopen(url, timeout=60) as r:
        tar = tarfile.open(fileobj=io.BytesIO(r.read()))
    return json.load(tar.extractfile("package/tags.json"))


def build(by, tags, version):
    icons = []
    for names in by.values():
        # The canonical name is the one with tags (an alias has none); a glyph whose name has no tags keeps its first
        name = next((n for n in names if n in tags), names[0])
        words = []
        for w in [n for n in names if n != name] + [t.lower() for t in tags.get(name, [])]:
            if w not in words:
                words.append(w)
        icons.append([name, " ".join(words)])
    icons.sort(key=lambda i: i[0])
    return {"lucide": version, "icons": icons}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--tags", help="lucide-static's tags.json, instead of fetching it")
    a = p.parse_args()
    by, version = font_icons(ICONS.read_text(encoding="utf-8"))
    tags = json.loads(Path(a.tags).read_text(encoding="utf-8")) if a.tags else fetch_tags(version)
    data = build(by, tags, version)
    # One icon a line, so a font update's diff shows what came and went
    lines = ",\n".join(json.dumps(i, ensure_ascii=False) for i in data["icons"])
    OUT.write_text(f'{{"lucide": {json.dumps(version)}, "icons": [\n{lines}\n]}}\n', encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(data['icons'])} icons, lucide-static {version}")


if __name__ == "__main__":
    main()
