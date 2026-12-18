#!/usr/bin/env python3
"""The bottom panel fits the window's width (#5350), which it takes whole (#5365): at the width of a 1000 px window every
Sound page (synth, FM, instrument, drums, audio) and the Effects page fit without a sideways scroll, the track's volume
and pan whole in the tabs' line, and knobs wrapped past the panel's height scroll up and down with the wheel, which then
doesn't turn them. In a 560 px window the synth's tiles (#5364) wrap and scroll up and down, and a click on one
picks it for the keyboard's knobs. In a 470 px window its page scrolls sideways: the wheel over a spot of no knob or
list, a sideways swipe even over a knob (which then doesn't turn), and a drag of the bar, all of them moving it, and its
end shows its Playing column whole; a knob's up and down scrolls its tiles. A panel that fits shows no bar. The Mixer
page's columns scroll the same way. Real wheel and mouse events (QtTest) on BottomPanel.qml with Song.qml and a stub
engine, in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/bottom_fit_test.py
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

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 400
        AppLook { id: look }
        QtObject {
            id: eng
            property var levels: ({})
            property real peak: 0
            property int armed: -1
            property real inputPeak: 0
            property var kits: [{ id: "808", name: "808" }, { id: "909", name: "909" }]
            property var programs: Array.from({ length: 128 }, (_, i) => "Program " + i)
            property string soundfont: "Test"
            property bool playing: false
            property bool ready: true
            property bool soundfontOwn: true
            property var inputs: []
            property string defaultInput: ""
            function send(o) {}
        }
        Song { id: song; engine: eng }
        Item {
            id: studio
            readonly property QtObject look: look
            readonly property QtObject engine: eng
            property string panelPage: "sound"
            readonly property bool effectsPage: panelPage === "effects"
            readonly property bool mixerPage: panelPage === "mixer"
            property var noteGroup: null      // the open note-effect group (#5367): none here
            readonly property var track: song.track
            readonly property var project: song.project
            function showPage(p) { panelPage = p }
            function audition(k, v) {}
        }
        QtObject { id: rec; property var ghosts: ({}); property var touched: ({}); property int synthRow: 0 }
        QtObject { id: takes; property int armed: -1; function toggle(id) {} }
        Item {
            id: all
            anchors.fill: parent
            BottomPanel { id: panel; x: 0; y: 0; width: 968; height: 330; studio: studio; song: song; recorder: rec; takes: takes }
        }
        TestCase {
            id: tc; when: false; name: "bottomfit"
            function find(from, name) {
                if (from.objectName === name && from.visible) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            function findAll(from, pre, out) {
                if (String(from.objectName).indexOf(pre) === 0 && from.visible) out.push(from)
                for (const c of from.children || []) findAll(c, pre, out)
                return out
            }
            // Whether an item is whole in the panel's view: the track's volume and pan, the synth's Playing column
            function whole(name) {
                const s = find(panel, name)
                const r = s.mapToItem(panel, s.width, 0).x, l = s.mapToItem(panel, 0, 0).x
                return l >= -0.5 && r <= panel.width + 0.5
            }
            function stripWhole() { return whole("trackLevel") }
            function bar() { return find(panel, "hscroll") }
            function pt(item, dx, dy) { return item.mapToItem(all, dx === undefined ? item.width / 2 : dx, dy === undefined ? item.height / 2 : dy) }
            function settle() { wait(120) }
            function page(kind, p) {
                song.pick(song.project.tracks.findIndex(t => t.kind === kind))
                studio.panelPage = p || "sound"
                settle()
            }
            // Every page at a width: no sideways scroll, the mix whole, and what scrolls up and down where knobs wrap
            function fits() {
                const out = {}
                for (const k of ["synth", "fm", "sampled", "drums", "audio"]) {
                    page(k)
                    out[k] = [panel.flick.contentWidth <= panel.width + 0.5, stripWhole(), bar() === null]
                }
                page("sampled", "effects")
                out.effects = [panel.flick.contentWidth <= panel.width + 0.5, stripWhole(), bar() === null]
                return out
            }
            function go() {
                const out = {}
                song.open({ bars: 8, beatsPerBar: 4, tempo: 110, reverb: { size: 0.5, tone: 0.5 }, delay: { time: 0.5, feedback: 0.3, tone: 0.5 }, tracks: [] }, "/nonexistent/x.studio")
                for (const k of ["synth", "fm", "sampled", "drums", "audio", "synth", "sampled", "drums", "fm"]) song.addTrack(k)
                song.pick(2)
                song.addEffect(2, "eq"); song.addEffect(2, "drive"); song.addEffect(2, "compressor")
                settle()

                // A 1400 px window's panel and a 1000 px one's: everything fits
                panel.width = 1368; out.wide = fits()
                panel.width = 968; out.mid = fits()
                // A window made shorter: the synth's tiles shrink with it, their foot inside the page (none cut off)
                page("synth"); panel.height = 420; settle(); panel.height = 330; settle()
                const sr = find(panel, "synthRows"), vs = find(sr, "vscroll")
                out.shrinks = vs.mapToItem(sr, 0, vs.height).y <= sr.height + 0.5

                // In a 560 px window the FM synth's knobs wrap past the height: the wheel over a knob scrolls them, and
                // doesn't turn it
                panel.width = 528
                page("fm")
                const box = find(panel, "vscroll"), knob = find(box, "knob:Bell")
                const before = song.track.fm.bell
                mouseWheel(all, pt(knob).x, pt(knob).y, 0, -120); settle()
                out.vscroll = [box.canScroll, box.flick.contentY > 0, song.track.fm.bell === before]
                // A drag of its bar to the foot: Vary in sight
                const vh = find(box, "vscrollHandle")
                const v0 = pt(vh)
                mousePress(all, v0.x, v0.y); mouseMove(all, v0.x, v0.y + 200, 10, Qt.LeftButton); mouseRelease(all, v0.x, v0.y + 200); settle()
                out.vdrag = Math.abs(box.flick.contentY - (box.flick.contentHeight - box.flick.height)) < 1

                // In a 560 px window the synth's tiles wrap, one under another, and scroll up and down, the page whole;
                // a click on a tile picks it for the keyboard's knobs
                page("synth")
                const tiles = find(find(panel, "synthRows"), "vscroll")
                out.synthTiles = [bar() === null, tiles.canScroll]
                const tone = find(panel, "tile:Tone")
                tiles.flick.contentY = tone.mapToItem(tiles.flick.contentItem, 0, 0).y; settle()
                const tp = pt(tone, tone.width - 6, 12)
                mouseClick(all, tp.x, tp.y); settle()
                out.pickTile = rec.synthRow === 3
                tiles.flick.contentY = 0; settle()

                // A 470 px window's panel: the synth's page scrolls sideways
                panel.width = 440
                page("synth")
                out.narrowBar = bar() !== null && panel.flick.contentX === 0
                // The wheel over the sound's picture, no knob or list: sideways
                const rows = find(panel, "synthRows"), sound = find(rows, "theSound")
                const spot = pt(sound, 30, sound.height / 2)
                mouseWheel(all, spot.x, spot.y, 0, -120); settle()
                out.wheel = panel.flick.contentX > 0
                // At its end the Playing column is whole; a sideways swipe over a knob scrolls back, the knob unturned
                panel.scrollTo(100000); settle()
                out.endWhole = whole("playingColumn")
                const rise = find(rows, "knob:Rise")
                const v1 = song.track.synth.ampRise, x1 = panel.flick.contentX
                mouseWheel(all, pt(rise).x, pt(rise).y, 120, 0); settle()
                out.swipe = [panel.flick.contentX < x1, song.track.synth.ampRise === v1]
                // Its up and down scrolls the tiles, as they scroll, and leaves the knob alone
                const box2 = find(rows, "vscroll"), rise2 = find(rows, "knob:Rise")
                mouseWheel(all, pt(rise2).x, pt(rise2).y, 0, -120); settle()
                out.turn = [box2.flick.contentY > 0, song.track.synth.ampRise === v1]
                // The bar's handle dragged to the start, then a click at the bar's end jumps there
                const h = find(panel, "hscrollHandle"), hp = pt(h)
                mousePress(all, hp.x, hp.y); mouseMove(all, hp.x - 400, hp.y, 10, Qt.LeftButton); mouseRelease(all, hp.x - 400, hp.y); settle()
                out.barStart = panel.flick.contentX === 0
                const b = bar(), bp = pt(b, b.width - 2)
                mouseClick(all, bp.x, bp.y); settle()
                out.barEnd = Math.abs(panel.flick.contentX - (panel.flick.contentWidth - panel.flick.width)) < 1
                // The wheel over the bar itself (in the margin under the panel) scrolls too
                const b2 = bar(), bw = pt(b2)
                mouseWheel(all, bw.x, bw.y, 0, 120); settle()
                out.barWheel = panel.flick.contentX < panel.flick.contentWidth - panel.flick.width - 1
                // At its narrowest an audio track on an 8-input interface (Mono) keeps its channel chips in its page,
                // and an instrument's offer of better sounds its Download button whole
                eng.inputs = [{ node: "", name: "Interface", channels: 8, monitor: false }]
                page("audio")
                const ap = find(panel, "audioPanel"), chips = []
                ;(function walk(it) { if (it.visible && it.hasOwnProperty("tinted")) chips.push(it); for (const k of it.children || []) walk(k) })(ap)
                out.channels = chips.length >= 10 && chips.every(ch => ch.mapToItem(ap, ch.width, 0).x <= ap.width + 0.5)
                eng.soundfontOwn = false
                page("sampled")
                const offer = find(panel, "betterSounds"), btn = offer ? offer.children.find(k => k.visible && k.label !== undefined) : null
                out.offer = btn !== null && btn.width + 0.5 >= btn.implicitWidth && btn.mapToItem(offer, btn.width, 0).x <= offer.width + 0.5
                eng.soundfontOwn = true

                // The Mixer: nine tracks don't fit at 968, two do (no bar)
                panel.width = 968
                studio.panelPage = "mixer"; settle()
                const mixer = find(panel, "mixerPanel"), mbar = find(mixer, "hscroll")
                const mflick = mbar.view
                mouseWheel(all, pt(mixer).x, pt(mixer).y + 100, 0, -120); settle()
                out.mixer = [mbar !== null, mflick.contentX > 0]
                const mh = find(mixer, "hscrollHandle"), mp = pt(mh)
                mousePress(all, mp.x, mp.y); mouseMove(all, mp.x + 2000, mp.y, 10, Qt.LeftButton); mouseRelease(all, mp.x + 2000, mp.y); settle()
                out.mixerEnd = Math.abs(mflick.contentX - (mflick.contentWidth - mflick.width)) < 1
                while (song.project.tracks.length > 2) song.removeTrack(song.project.tracks.length - 1)
                settle()
                out.mixerFits = find(mixer, "hscroll") === null && mflick.contentX === 0

                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""

FIT = {k: [True, True, True] for k in ("synth", "fm", "sampled", "drums", "audio", "effects")}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class BottomFit(unittest.TestCase):
    maxDiff = None
    def test_fits_and_scrolls(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "wide": FIT,
            "mid": FIT,
            "vscroll": [True, True, True],
            "vdrag": True,
            "narrowBar": True,
            "wheel": True,
            "endWhole": True,
            "swipe": [True, True],
            "turn": [True, True],
            "synthTiles": [True, True],
            "pickTile": True,
            "shrinks": True,
            "barStart": True,
            "barEnd": True,
            "barWheel": True,
            "channels": True,
            "offer": True,
            "mixer": [True, True],
            "mixerEnd": True,
            "mixerFits": True,
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
