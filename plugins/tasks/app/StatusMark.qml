import QtQuick
import qs
import "Kinds.js" as Kinds

// A task's mark where a checkbox used to be: what its Claude session is doing (Status.js). Working turns; asking and
// permission are red and orange; replied and done are a dot in the theme colour, as an unread message; failed a red
// alert; no session, a closed or stopped one or an effort waiting for its tasks inside, the task's type's glyph
// (bug, blocks, lightbulb: a ring there read as a checkbox to tick, #4222), faint, or dim as its ring was for a closed or
// stopped session; without a type, a ring there, so the row still has a mark (#3870 took it away, but a row without
// it looked empty, #4216; a dot in its place was too faint, #4222). A done
// task: a check; one Claude said is done, waiting for your review and Done (ready, #4054): a full ball in the theme
// colour, the ring filled in, not a check, which read as done already (#4067); one whose branch waits to land (land,
// #4066): a merge in it.
Item {
    id: m
    required property var c
    property string kind: ""
    property bool done: false
    property string taskKind: ""     // the task's type (Kinds.js): its glyph where no session has a word to say
    // Nothing for the user to act on from the session: the type speaks for the row (#4222)
    readonly property bool bare: !done && ["", "effort", "closed", "stopped"].indexOf(kind) >= 0
    readonly property var typeOf: bare ? Kinds.of(taskKind) : null
    implicitWidth: 22
    implicitHeight: 22

    readonly property bool glyph: done || typeOf !== null || ["working", "asking", "permission", "failed", "land", "plan"].indexOf(kind) >= 0
    readonly property color tint: kind === "asking" || kind === "failed" ? c.danger : kind === "permission" ? c.warning
                                : kind === "working" || kind === "replied" || kind === "done" || kind === "ready" || kind === "land" || kind === "plan" ? c.primary : c.faint

    Rectangle {
        anchors.centerIn: parent
        visible: !m.glyph
        // Ready's ball is the ring's size, larger than an unread reply's dot, so the two don't read as one (#4067)
        readonly property bool filled: m.kind === "replied" || m.kind === "done" || m.kind === "ready"
        width: m.kind === "replied" || m.kind === "done" ? 10 : 14
        height: width
        radius: width / 2
        color: filled ? m.tint : "transparent"
        border.width: filled ? 0 : 1.5
        border.color: m.kind === "closed" || m.kind === "stopped" ? m.c.dim : m.c.faint
    }
    Text {
        id: icon
        anchors.centerIn: parent
        visible: m.glyph
        text: Icons.g(m.done ? "check" : m.typeOf ? m.typeOf.icon : m.kind === "land" ? "git-merge" : m.kind === "plan" ? "list-checks" : m.kind === "working" ? "loader-circle" : m.kind === "failed" ? "circle-alert"
                      : m.kind === "permission" ? "shield-alert" : "message-circle-question")
        font.family: Icons.familyLight
        font.pixelSize: m.typeOf ? 16 : 17
        color: m.done || (m.typeOf && (m.kind === "closed" || m.kind === "stopped")) ? m.c.dim : m.tint
        // Spin's shared clock, 20 frames a second, not one animation per mark at the display's rate (#3989). Upright
        // when not turning, so the next glyph (asking's question mark) doesn't stand tilted (#3931).
        rotation: m.spinning ? Spin.angle : 0
    }
    // Turning only while the window shows: a hidden one (closing only hides it, #3967) needs no frames
    readonly property bool spinning: kind === "working" && !done && m.Window.visibility !== Window.Hidden
    // Counted in Spin.users once at most, whatever order the change and completion come in
    property bool counted: false
    function count(on) { if (on !== counted) { counted = on; Spin.users += on ? 1 : -1 } }
    onSpinningChanged: count(spinning)
    Component.onCompleted: count(spinning)
    Component.onDestruction: count(false)
}
