#!/usr/bin/env python3
"""The synth page's picture of the sound worked out cheaply (#5376, scope.js): the same points as synthrows.js's lane()
gives, as SoundScope.qml drew it before, for every preset with its knobs at the ends and between, each curve (Loudness,
Brightness, Pitch) and widths of the window; and each layer's key covers what it reads, so a layer is drawn again
whenever its picture would change, and a knob of another tile leaves the wave alone (what kept a knob's turn from
taking 7–8 ms a frame). Then the picture in Quickshell offscreen: the wave layer drawn once while a Brightness knob turns
and again when a Loudness one does or the theme's colour changes. scope.js and synthrows.js run here in node, their pragma and import lines left out.

    .github/ci/check.py --test plugins/studio/app/scope_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
QS = shutil.which("qs")

# The picture as SoundScope.qml worked it out before #5376, a lane() call a point
REFERENCE = r'''
function refWave(m, W, H, total, hold) {
    const top = 6, n = Math.max(60, Math.round(W / 2)), cycles = Math.max(20, Math.round(W / 9)), out = []
    for (let i = 0; i <= n * 3; i++) {
        const t = i / (n * 3) * total
        const a = lane("loud", m, t, hold)
        const w = lane("tone", m, t, hold) * 3, ph = (t / total * cycles) % 1
        const shapes = [Math.sin(2 * Math.PI * ph), 1 - 4 * Math.abs(ph - 0.5), 1 - 2 * ph, ph < 0.5 ? 1 : -1]
        const k = Math.min(2, Math.floor(w)), f = w - k
        out.push(H / 2 - (shapes[k] * (1 - f) + shapes[k + 1] * f) * a * (H / 2 - top))
    }
    return out
}
function refCurve(id, m, W, total, hold) {
    const n = Math.max(60, Math.round(W / 2)), out = []
    for (let i = 0; i <= n; i++) out.push(lane(id, m, i / n * total, hold))
    return out
}
'''


def strip(path):
    return "\n".join(l for l in path.read_text(encoding="utf-8").splitlines()
                     if not l.startswith(".pragma") and not l.startswith(".import"))


def run(body):
    src = (strip(HERE / "synthrows.js")
           + "\nconst Rows = { cutoffKnob: cutoffKnob, BEND_SEMI: BEND_SEMI }\n"
           + "const Scope = (function () {\n" + strip(HERE / "scope.js")
           + "\nreturn { wave, curve, waveKey, curveKey, WAVE_READS, CURVE_READS } })()\n"
           + strip(HERE / "presets.js").replace("var LIST", "var PRESETS", 1).replace("LIST", "PRESETS")
           + REFERENCE + body)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src, encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


# Every preset as it is, with every row knob at 0, at 1 and at 0.37, and with Vary's nudges
SOUNDS = r'''
const sounds = []
for (const p of PRESETS) {
    sounds.push(p.synth)
    for (const v of [0, 1, 0.37]) {
        const s = Object.assign({}, p.synth)
        for (const k of ROW_KEYS) s[k] = v
        sounds.push(s)
    }
}
'''


@unittest.skipUnless(NODE, "needs node")
class Points(unittest.TestCase):
    def test_the_picture_is_lanes_as_before(self):
        worst = run(SOUNDS + r'''
let worst = 0, cases = 0
for (const s of sounds) {
    const m = mapped(s)
    for (const [W, H] of [[1052, 180], [300, 72], [97, 40]]) {
        const a = Scope.wave(m, W, H, 4, 2), b = refWave(m, W, H, 4, 2)
        if (a.length !== b.length) throw new Error("wave " + a.length + " points, before " + b.length)
        for (let i = 0; i < a.length; i++) worst = Math.max(worst, Math.abs(a[i] - b[i]))
        for (const id of ["loud", "bright", "pitch"]) {
            const c = Scope.curve(id, m, W, 4, 2), r = refCurve(id, m, W, 4, 2)
            if (c.length !== r.length) throw new Error(id + " " + c.length + " points, before " + r.length)
            for (let i = 0; i < c.length; i++) worst = Math.max(worst, Math.abs(c[i] - r[i]))
        }
        cases++
    }
}
process.stdout.write(JSON.stringify({ worst: worst, cases: cases }))
''')
        self.assertGreater(worst["cases"], 50)
        self.assertLess(worst["worst"], 1e-9)

    def test_a_key_changes_whenever_its_picture_does(self):
        # Each thing a mapped sound has nudged alone: where the layer's points move, its key must have moved too, or the
        # layer would stay as it was drawn
        missed = run(SOUNDS + r'''
const missed = []
const same = (a, b) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-12)
for (const s of sounds.slice(0, 40)) {
    const m = mapped(s)
    for (const f in m) {
        const n = Object.assign({}, m)
        n[f] = typeof m[f] === "number" ? m[f] * 1.3 + 0.05 : m[f]
        if (!same(Scope.wave(m, 400, 100, 4, 2), Scope.wave(n, 400, 100, 4, 2)) && Scope.waveKey(m) === Scope.waveKey(n))
            missed.push("wave:" + f)
        for (const id of ["loud", "bright", "pitch"])
            if (!same(Scope.curve(id, m, 400, 4, 2), Scope.curve(id, n, 400, 4, 2)) && Scope.curveKey(id, m) === Scope.curveKey(id, n))
                missed.push(id + ":" + f)
    }
}
process.stdout.write(JSON.stringify([...new Set(missed)]))
''')
        self.assertEqual(missed, [])

    def test_another_tiles_knob_leaves_the_wave_alone(self):
        keys = run(r'''
const s = Object.assign({}, PRESETS[0].synth), out = {}
const k0 = Scope.waveKey(mapped(s))
for (const k of ["cutRest", "cutPeak", "cutWobble", "pitchBend", "pitchWobble", "widthDetune", "ampRise", "toneShift"]) {
    const t = Object.assign({}, s); t[k] = 0.83
    out[k] = Scope.waveKey(mapped(t)) === k0
}
process.stdout.write(JSON.stringify(out))
''')
        self.assertEqual(keys, {"cutRest": True, "cutPeak": True, "cutWobble": True, "pitchBend": True,
                                "pitchWobble": True, "widthDetune": True, "ampRise": False, "toneShift": False})


SHELL = r'''
import QtQuick
import Quickshell
import "synthrows.js" as Rows
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 800; implicitHeight: 200
        property var synth: ({ wave: 0.67, bright: 0.55, shape: 0.3, length: 0.5 })
        property string overlay: "bright"
        SoundScope {
            id: sc
            anchors.fill: parent
            c: QtObject { id: look; property color primary: "#8888ff"; property color text: "#ffffff" }
            m: Rows.mapped(win.synth)
            overlay: win.overlay
            colour: "#ff9f43"
        }
        function layer(name) { for (const k of sc.children) if (k.objectName === name) return k; return null }
        property int step: 0
        property var out: ({})
        Timer {
            interval: 60; repeat: true; running: true
            onTriggered: {
                const wave = win.layer("scopeWave"), curve = win.layer("scopeCurve")
                // First the picture as it opens, then a Brightness knob's turn, then a Loudness one's
                if (win.step === 0) { win.out.opened = [wave.painted, curve.painted] }
                else if (win.step <= 8) { const s = Object.assign({}, win.synth); s.cutRest = win.step / 10; win.synth = s }
                else if (win.step === 9) { win.out.bright = [wave.painted, curve.painted] }
                else if (win.step <= 13) { const s = Object.assign({}, win.synth); s.ampTail = win.step / 20; win.synth = s }
                else if (win.step === 14) { win.out.loud = [wave.painted, curve.painted]; look.primary = "#44cc88" }
                else { win.out.theme = [wave.painted, curve.painted]; console.warn("RESULT " + JSON.stringify(win.out)); Qt.exit(0) }
                win.step++
            }
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Layers(unittest.TestCase):
    def test_a_brightness_knob_redraws_only_its_curve(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("SoundScope.qml", "scope.js", "synthrows.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
            wave0, curve0 = out["opened"]
            self.assertGreaterEqual(wave0, 1)
            # Eight steps of Brightness: the curve each time (one a frame at most), the wave not once
            self.assertEqual(out["bright"][0], wave0)
            self.assertGreater(out["bright"][1], curve0)
            # Loudness's tail changes the wave too
            self.assertGreater(out["loud"][0], wave0)
            # Another theme's colour: the wave drawn in it
            self.assertGreater(out["theme"][0], out["loud"][0])


if __name__ == "__main__":
    unittest.main()
