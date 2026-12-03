import QtQuick
import qs
import qs.kit

// A task's mark where a checkbox used to be: what its Claude session is doing (Status.js). Working turns; asking and
// permission are red and orange; replied and done are a dot in the theme colour, as an unread message; failed a red
// alert; no session, a closed or stopped one or an effort waiting for its tasks inside, the faint ring (dim for a closed
// or stopped session). A done task: a check; one Claude said is done, waiting for your review and Done (ready, #4054):
// a full ball in the theme colour, the ring filled in, not a check, which read as done already (#4067); one whose
// branch waits to land (land, #4066): a merge in it.
// The type's glyph that stood in for the ring (#4222) is gone: the row's chip says the type, and the ring is a checkbox
// again, so Tasks works as a plain tasks app without Claude (#4275). Where clickable is set (the list's rows) a click on
// the ring, a done task's check, Ready's ball or Land's merge is the list's Ctrl D (toggled); a turn running, asking,
// waiting for permission or your reply isn't one to tick off while Claude is on it, so the mark only says why.
Item {
    id: m
    required property var c
    property string kind: ""
    property bool done: false
    property bool clickable: false
    signal toggled()
    // Nothing for the user to act on from the session: a plain checkbox
    readonly property bool bare: !done && ["", "effort", "closed", "stopped"].indexOf(kind) >= 0
    // A click does Done (or opens a done one again) on the ring, Ready's ball and Land's merge, as the row's Done (an
    // unlanded branch still waits in Needs you); not where Claude is on it, a plan waits or a run failed (Companion's
    // marks the same, #4277)
    readonly property bool acts: clickable && (done || bare || kind === "ready" || kind === "land")
    readonly property string tip: !clickable ? ""
        : done ? "Open it again"
        : acts ? "Mark it done"
        : kind === "working" ? "Claude is at work on it"
        : kind === "replied" || kind === "done" ? "Your turn: the run waits for you"
        : kind === "asking" ? "Claude asks you something"
        : kind === "permission" ? "Claude waits for your permission"
        : kind === "plan" ? "Its plan waits for you"
        : kind === "failed" ? "Its run failed" : ""
    implicitWidth: 22
    implicitHeight: 22

    readonly property bool glyph: done || ["working", "asking", "permission", "failed", "land", "plan"].indexOf(kind) >= 0
    readonly property color tint: kind === "asking" || kind === "failed" ? c.danger : kind === "permission" ? c.warning
                                : kind === "working" || kind === "replied" || kind === "done" || kind === "ready" || kind === "land" || kind === "plan" ? c.primary : c.faint
    readonly property bool hot: acts && hover.hovered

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
        // Under the pointer the ring takes the theme colour, as a checkbox to press
        border.color: m.hot ? m.c.primary : m.kind === "closed" || m.kind === "stopped" ? m.c.dim : m.c.faint
    }
    Text {
        id: icon
        anchors.centerIn: parent
        visible: m.glyph
        text: Icons.g(m.done ? "check" : m.kind === "land" ? "git-merge" : m.kind === "plan" ? "list-checks" : m.kind === "working" ? "loader-circle" : m.kind === "failed" ? "circle-alert"
                      : m.kind === "permission" ? "shield-alert" : "message-circle-question")
        font.family: Icons.familyLight
        font.pixelSize: 17
        color: m.hot ? m.c.primary : m.done ? m.c.dim : m.tint
        // Spin's shared clock, 20 frames a second, not one animation per mark at the display's rate (#3989). Upright
        // when not turning, so the next glyph (asking's question mark) doesn't stand tilted (#3931).
        rotation: m.spinning ? Spin.angle : 0
    }
    // The pointer's target is larger than the mark (34 px, near the touch guidelines' 44 in a 58 px row). A mark that
    // doesn't act keeps the arrow and lets the click through to the row, which opens the page
    Item {
        id: hit
        anchors.centerIn: parent
        width: 34; height: 34
        HoverHandler { id: hover; enabled: m.clickable; cursorShape: m.acts ? Qt.PointingHandCursor : Qt.ArrowCursor }
        TapHandler { enabled: m.acts; onTapped: m.toggled() }
    }
    Tip {
        x: -6; y: parent.height + 10
        c: m.c; text: m.tip; keys: m.acts ? "Ctrl D" : ""; hovered: hover.hovered
    }
    // Whether a point (in the mark's parent) is on the clickable mark: the row's own TapHandler sees the same press
    function takes(item, point) {
        if (!acts) return false
        return hit.contains(hit.mapFromItem(item, point))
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
