pragma Singleton
import QtQuick

// The working marks' turn, one clock for them all: Tasks' StatusMark (#3989) and the sessions bar's chips
// (SessionChip, #3999; this file is the desktop's, linked into Tasks' window). A RotationAnimation per mark redrew the
// whole window at the display's rate, 120 frames a second on a laptop's panel, for as long as a run worked: some 10 %
// of a core in Tasks and as much again in Hyprland, which composites each frame. A small glyph turning at 20 frames
// looks the same, and one shared timer keeps the marks in step, so several of them still make one frame. It runs only
// while a shown mark turns (users), so a hidden window or a bar without a working session doesn't wake at all.
QtObject {
    id: spin
    readonly property int period: 1400          // ms a turn, as the animation's
    readonly property int step: 50              // ms a frame: 20 a second
    property int users: 0
    // The clock's time (ms), for a mark with a period of its own (the chips' 1.6 s turn and breath)
    property real now: 0
    // Degrees, from the clock rather than counted up: a late tick doesn't slow the turn
    readonly property real angle: (now % period) / period * 360

    readonly property Timer clock: Timer {
        interval: spin.step
        repeat: true
        running: spin.users > 0
        triggeredOnStart: true
        onTriggered: spin.now = Date.now()
    }
}
