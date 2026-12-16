#!/usr/bin/env python3
"""Writes docs/screenshots/hub.svg: the Hub in the middle, a laptop, a desktop, a phone and a tablet around it, and
data as dots going from one device up to the Hub and from there down to the other three (#5241).

Generated rather than drawn by hand: each dot's timing and each screen's flash follow from one schedule, which is
tedious and easy to get wrong by hand. Run it again after a change here: python3 docs/screenshots/hub-svg.py

Plain SVG with a CSS animation and no script, so it works as an <img> (the website, GitHub's README). Under
prefers-reduced-motion it stands still on one moment of the loop: the laptop's change going up and out again.
"""
import math
from pathlib import Path

W, H = 960, 600
HUB = (480, 300)
DX, DY = 300, 170                 # every device sits the same distance from the Hub, so all lines share one motion
PHASE = 2.4                       # seconds a device's change takes: up to the Hub, then down to the others
PERIOD = PHASE * 4
NEAR, FAR = 50, 295               # a dot's run along its line, from behind the device to behind the Hub
BURST = (0, 0.16, 0.32)           # each change is a short train of dots

# The website's palette (nightdrive-website public/css: --pink, --cyan, --orange, --sun-top, --accent …)
BG, SURFACE, LINE, TEXT, MUTED, DIM = "#0a0716", "#161028", "#2c2242", "#ece6f5", "#a99fbd", "#6f6585"
ACCENT, ACCENT_SOFT = "#c071eb", "#e0bff2"
COLOURS = ["#ff4fa3", "#7dcfff", "#ff9e64", "#ffd36e"]    # laptop, desktop, phone, tablet: a change keeps its sender's

DEVICES = [(HUB[0] - DX, HUB[1] - DY), (HUB[0] + DX, HUB[1] - DY), (HUB[0] - DX, HUB[1] + DY), (HUB[0] + DX, HUB[1] + DY)]


def pct(t):
    return f"{(t % PERIOD) / PERIOD * 100:.2f}%"


def screen_rows(x, y, w, h, k):
    """Three rows of an app (a mark and a line) inside a screen. The first one's mark is the device's colour, the one its
    changes travel in, and its line flashes as changes come and go."""
    pad, gap = w * 0.12, h / 4
    out = []
    for i in range(3):
        ry = y + gap * (i + 1)
        lw = (w - pad * 2 - 14) * (0.85, 0.6, 0.72)[i]
        cls = f' class="row{k}"' if i == 0 else ""
        out.append(f'<circle cx="{x + pad + 3:.1f}" cy="{ry:.1f}" r="3.5" fill="{COLOURS[k] if i == 0 else DIM}"/>'
                   f'<rect{cls} x="{x + pad + 14:.1f}" y="{ry - 3:.1f}" width="{lw:.1f}" height="6" rx="3" fill="{LINE}"/>')
    return "".join(out)


def device(k):
    cx, cy = DEVICES[k]
    body = f'fill="{SURFACE}" stroke="{ACCENT_SOFT}" stroke-width="3" stroke-linejoin="round"'
    inner = f'fill="{BG}"'
    if k == 0:    # laptop
        return (f'<rect x="{cx - 85}" y="{cy - 62}" width="170" height="108" rx="9" {body}/>'
                f'<rect x="{cx - 75}" y="{cy - 52}" width="150" height="88" rx="3" {inner}/>'
                + screen_rows(cx - 75, cy - 52, 150, 88, k) +
                f'<path d="M{cx - 98} {cy + 50}h196l12 13a3 3 0 0 1-2 5h-216a3 3 0 0 1-2-5z" {body}/>'
                f'<rect x="{cx - 18}" y="{cy + 50}" width="36" height="5" rx="2.5" fill="{LINE}"/>')
    if k == 1:    # desktop
        return (f'<rect x="{cx - 14}" y="{cy + 50}" width="28" height="22" {body}/>'
                f'<rect x="{cx - 45}" y="{cy + 70}" width="90" height="8" rx="4" {body}/>'
                f'<rect x="{cx - 102}" y="{cy - 72}" width="204" height="126" rx="9" {body}/>'
                f'<rect x="{cx - 92}" y="{cy - 62}" width="184" height="106" rx="3" {inner}/>'
                + screen_rows(cx - 92, cy - 62, 184, 106, k))
    if k == 2:    # phone
        return (f'<rect x="{cx - 37}" y="{cy - 68}" width="74" height="136" rx="15" {body}/>'
                f'<rect x="{cx - 29}" y="{cy - 56}" width="58" height="112" rx="5" {inner}/>'
                f'<rect x="{cx - 9}" y="{cy - 63}" width="18" height="3" rx="1.5" fill="{LINE}"/>'
                + screen_rows(cx - 29, cy - 56, 58, 90, k))
    return (f'<rect x="{cx - 92}" y="{cy - 64}" width="184" height="128" rx="15" {body}/>'    # tablet
            f'<rect x="{cx - 80}" y="{cy - 54}" width="160" height="108" rx="4" {inner}/>'
            f'<circle cx="{cx + 86}" cy="{cy}" r="2" fill="{LINE}"/>'
            + screen_rows(cx - 80, cy - 54, 160, 108, k))


def hub():
    x, y = HUB
    bays = "".join(
        f'<rect x="{x - 48}" y="{y - 52 + i * 36}" width="96" height="28" rx="5" fill="{BG}" stroke="{LINE}" stroke-width="2"/>'
        f'<rect x="{x - 38}" y="{y - 41 + i * 36}" width="40" height="6" rx="3" fill="{LINE}"/>'
        f'<circle class="led" style="animation-delay:{-i * 0.8:.1f}s" cx="{x + 34}" cy="{y - 38 + i * 36}" r="4" fill="{ACCENT}"/>'
        for i in range(3))
    return (f'<circle cx="{x}" cy="{y}" r="150" fill="url(#glow)"/>'
            f'<circle class="ring" cx="{x}" cy="{y}" r="92" fill="none" stroke="{ACCENT}" stroke-width="3" opacity=".35"/>'
            f'<rect x="{x - 62}" y="{y - 68}" width="124" height="128" rx="14" fill="{SURFACE}" stroke="{ACCENT_SOFT}" stroke-width="3"/>'
            + bays +
            f'<text x="{x}" y="{y + 132}" text-anchor="middle" fill="{TEXT}" font-size="24" font-weight="700" letter-spacing="1"'
            f' font-family="JetBrains Mono,ui-monospace,Menlo,Consolas,monospace">Hub</text>')


def links():
    """Each device's line to the Hub, in a group turned along it: a dot only moves along x, the same for all four."""
    lines, dots, still = [], [], []
    for k, (dx, dy) in enumerate(DEVICES):
        angle = math.degrees(math.atan2(HUB[1] - dy, HUB[0] - dx))
        length = math.hypot(HUB[0] - dx, HUB[1] - dy)
        g = f'<g transform="translate({dx} {dy}) rotate({angle:.2f})">'
        lines.append(f'{g}<line x2="{length:.1f}" stroke="{ACCENT}" stroke-opacity=".6" stroke-width="4"'
                     f' stroke-linecap="round" stroke-dasharray="0.1 11"/></g>')
        moving = []
        for sender in range(4):
            kind = "up" if sender == k else "down"
            for b in BURST:
                delay = sender * PHASE + b - PERIOD          # negative: the loop is already under way when it opens
                moving.append(f'<circle class="{kind} c{sender}" style="animation-delay:{delay:.2f}s" r="7"/>')
        dots.append(g + "".join(moving) + "</g>")
        # The still for reduced motion: the laptop's change, up its line and down the others
        xs = (140, 195, 250) if k == 0 else (130, 190, 250)
        still.append(g + "".join(f'<circle class="c0" cx="{x}" r="7"/>' for x in xs) + "</g>")
    return "".join(lines), "".join(dots), "".join(still)


def keyframes():
    up_end, down_start, down_end = 1.06, 1.2, 2.26
    css = [
        f"@keyframes up{{0%{{transform:translateX({NEAR}px);opacity:0}}1%{{opacity:1}}"
        f"{pct(up_end)}{{transform:translateX({FAR}px);opacity:1}}{pct(up_end + 0.1)},100%{{transform:translateX({FAR}px);opacity:0}}}}",
        f"@keyframes down{{0%,{pct(down_start)}{{transform:translateX({FAR}px);opacity:0}}{pct(down_start + 0.1)}{{opacity:1}}"
        f"{pct(down_end)}{{transform:translateX({NEAR}px);opacity:1}}{pct(down_end + 0.1)},100%{{transform:translateX({NEAR}px);opacity:0}}}}",
    ]
    # A screen's first row lights in the change's colour: its own as it sends, another's as that one arrives
    for k in range(4):
        steps = []
        for sender in range(4):
            t = sender * PHASE + (0 if sender == k else down_end)
            steps.append((t, COLOURS[sender]))
        frames = [f"0%,100%{{fill:{LINE}}}"]
        for t, c in sorted(steps):
            if t < 0.05:
                frames[0] = f"0%{{fill:{c}}}100%{{fill:{LINE}}}"
                frames.append(f"{pct(t + 0.9)}{{fill:{LINE}}}")
                continue
            frames.append(f"{pct(t - 0.05)}{{fill:{LINE}}}{pct(t + 0.05)}{{fill:{c}}}{pct(min(t + 0.9, PERIOD - 0.01))}{{fill:{LINE}}}")
        css.append(f"@keyframes s{k}{{{''.join(frames)}}}.row{k}{{animation:s{k} {PERIOD}s linear infinite}}")
    # The Hub's ring catches each change as it passes through
    ring = [f"0%,100%{{stroke:{ACCENT};opacity:.35}}"]
    for sender in range(4):
        t = sender * PHASE + up_end
        ring.append(f"{pct(t - 0.05)}{{stroke:{ACCENT};opacity:.35}}{pct(t + 0.05)}{{stroke:{COLOURS[sender]};opacity:.9}}"
                    f"{pct(t + 0.7)}{{stroke:{ACCENT};opacity:.35}}")
    css.append(f"@keyframes ring{{{''.join(ring)}}}")
    return "".join(css)


def svg():
    lines, dots, still = links()
    colours = "".join(f".c{i}{{fill:{c};stroke:{c};stroke-opacity:.3;stroke-width:6}}" for i, c in enumerate(COLOURS))
    style = (
        colours + keyframes() +
        f".up{{animation:up {PERIOD}s ease-in-out infinite}}.down{{animation:down {PERIOD}s ease-in-out infinite}}"
        f".up,.down{{opacity:0}}.ring{{animation:ring {PERIOD}s linear infinite}}"
        f"@keyframes led{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}.led{{animation:led 2.4s steps(2) infinite}}"
        f".still{{display:none}}"
        f"@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.moving{{display:none}}.still{{display:inline}}"
        f".row0{{fill:{COLOURS[0]}}}.row1,.row2,.row3{{fill:{LINE}}}.ring{{stroke:{COLOURS[0]};opacity:.9}}}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"'
        f' aria-label="Nightdrive Hub in the middle; a laptop, a desktop, a phone and a tablet send their changes'
        f' to it, and it passes each one on to the others">'
        f'<style>{style}</style>'
        f'<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#140d29"/>'
        f'<stop offset="1" stop-color="{BG}"/></linearGradient>'
        f'<radialGradient id="glow"><stop offset="0" stop-color="{ACCENT}" stop-opacity=".28"/>'
        f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></radialGradient>'
        f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
        f'<path d="M40 0H0V40" fill="none" stroke="{ACCENT}" stroke-opacity=".07" stroke-width="1"/></pattern></defs>'
        f'<rect width="{W}" height="{H}" rx="24" fill="url(#bg)"/><rect width="{W}" height="{H}" rx="24" fill="url(#grid)"/>'
        + lines + f'<g class="moving">{dots}</g><g class="still">{still}</g>'
        + hub() + "".join(device(k) for k in range(4)) + "</svg>\n"
    )


if __name__ == "__main__":
    out = Path(__file__).with_name("hub.svg")
    out.write_text(svg())
    print(out, len(out.read_bytes()), "bytes")
