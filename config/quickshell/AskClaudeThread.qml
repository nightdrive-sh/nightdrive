import QtQuick
import qs.kit as Kit
import "AskClaudeMarkdown.js" as Md

// Ask Claude's conversation as it goes (AskClaudeSession): your requests in a darker box at the right, as in a chat (at
// most youShare of the width, narrower for a short one), each step Claude takes as a row with its glyph (pulsing while
// it runs, dim once done, red with ✕ when it failed), Ask Claude's robot while it thinks, and its answer's text as it is
// written, as formatted Markdown (AskClaudeMarkdown.js); your requests stay plain text. Under a turn's answer, the
// result cards Claude added while it ran (AskClaudeResults.qml, #2245), in line with its text.
// It knows nothing of where it is shown (Ask Claude's toast, AskClaudePanel.qml): give it a width, maxHeight and the font.
// The requests and answers can be selected with the mouse (#1904), one message at a time; copySelection() copies it.
// The keyboard stays with the field: the text takes no focus, and the view's owner asks for the copy (⌘C there).
Item {
    id: t
    property int maxHeight: 400
    property int fontSize: 17
    property int fontWeight: Theme.weight.normal   // the launcher's (#3977: Light read thin in Inter)

    // --- Tunables ---
    readonly property int stepHeight: 30
    readonly property int inset: 14      // text starts here, as in the search field and the request's box
    readonly property int textX: inset + 28   // Claude's part: the steps' text, after their glyph
    // Claude's answers have no glyph (#3977): their text 8 px in from the field's box's left edge, as Tasks' thread
    // (its box 14 from the side, the words 22), the field's own words 16 in
    readonly property int answerX: youInset + 8
    readonly property int gap: 10
    readonly property real youShare: 0.7    // the most of the width your request's box takes
    readonly property int narrowCards: 440  // a thread narrower than this (a phone's screen) gives its cards the whole width
    readonly property int cardX: width < narrowCards ? 0 : textX
    readonly property int cardW: width < narrowCards ? width : width - textX - inset

    property var session: AskClaudeSession   // the toast's, or a window's own (#4502)
    // The message whose text is selected: selecting in another clears it, so there is one selection to copy
    property var selection: null
    readonly property string selectedText: selection ? selection.selectedText : ""
    function copySelection() {
        if (selectedText === "") return false
        // Rich text's selection ends its paragraphs and lines with Unicode's separators, not newlines
        clip.copy(selectedText.replace(/[\u2028\u2029]/g, "\n"))
        return true
    }
    ClipCopy { id: clip }
    // The result cards' one player: a sound started on one card stops another's (AskClaudeCardSound)
    Kit.AppAudio { id: player; app: "Ask Claude" }
    Kit.AppLook { id: look }   // the kit's colours, for a request's attachments (AppFileRefs)
    // A right click on a link in an answer: Open Link, Copy URL, Copy Link Text (#5398), as Tasks' thread has
    Kit.AppLinkMenu { id: linkMenu; c: look; openLink: link => t.openLink(link) }
    function openLink(link) { if (/^https?:\/\//i.test(link)) Qt.openUrlExternally(link) }
    readonly property bool thinking: session.busy && session.live === "" && !session.entries.some(e => e.kind === "step" && e.state === "run")
    implicitHeight: Math.min(col.implicitHeight, maxHeight)
    clip: true
    property color youColor: Theme.card   // your requests' bubbles (Ask Claude's toast gives its field's, #3704)
    property int youInset: 0              // their right edge in from the thread's, to line up with what's below them
    // The card's colour: the text fades into it at the bottom while there's more below (#3704)
    property color fadeColor: "transparent"
    readonly property int fadeH: 36

    // PgUp / PgDn (dir -1 / 1): most of a view's height, so a line stays in sight across the jump
    function page(dir) {
        view.contentY = Math.max(0, Math.min(view.contentHeight - view.height, view.contentY + dir * (view.height - 2 * stepHeight)))
    }

    // A step's glyph and text, or the thinking row's
    component StepRow: Row {
        property string glyph: ""
        property string text: ""
        property bool thinking: false   // Claude's own row: its robot in the glyph's place, looking about (AskClaudeGlyph)
        property string phase: "done"   // run | done | error | stop (not `state`: Item has one)
        spacing: 12
        height: t.stepHeight
        Text {
            id: mark
            anchors.verticalCenter: parent.verticalCenter
            width: 20
            horizontalAlignment: Text.AlignHCenter
            text: parent.thinking ? "" : Icons.g(parent.glyph)
            color: parent.phase === "error" ? Theme.danger : parent.phase === "run" ? Theme.accent : Theme.dim
            font { family: Icons.family; pixelSize: 16 }
            SequentialAnimation on opacity {
                running: mark.parent.phase === "run" && !mark.parent.thinking; loops: Animation.Infinite
                onStopped: mark.opacity = 1
                NumberAnimation { to: 0.35; duration: 600; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 600; easing.type: Easing.InOutSine }
            }
            AskClaudeGlyph {
                anchors.centerIn: parent
                visible: mark.parent.thinking
                size: 16
                color: mark.color
                running: visible
            }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: t.width - t.inset - 28 - (tail.visible ? tail.width + 12 : 0)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: parent.text
            color: parent.phase === "run" ? Theme.text : Theme.dim
            font { family: Theme.font; pixelSize: t.fontSize - 3; weight: t.fontWeight }
        }
        Text {
            id: tail
            visible: parent.phase === "error"   // done needs no mark: the glyph stops pulsing and dims
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("x")
            color: Theme.danger
            font { family: Icons.family; pixelSize: 14 }
        }
    }
    // Read-only TextEdit rather than Text, for the selection. activeFocusOnPress off: a click must not take the keys from
    // the field (Enter would no longer send); persistentSelection keeps the selection drawn without focus.
    component Said: TextEdit {
        id: said
        width: t.width
        leftPadding: t.inset
        rightPadding: t.inset
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.PlainText
        readOnly: true
        selectByMouse: true
        activeFocusOnPress: false
        persistentSelection: true
        selectionColor: Theme.sel
        selectedTextColor: color
        color: Theme.text
        font { family: Theme.font; pixelSize: t.fontSize; weight: t.fontWeight }
        onSelectedTextChanged: {
            if (selectedText === "") { if (t.selection === said) t.selection = null; return }
            if (t.selection && t.selection !== said) t.selection.deselect()
            t.selection = said
        }
    }
    // Claude's own words: the text a little smaller than the field's and in line with the
    // field's box's edge, with no glyph before them (#3977); an error in the same place
    component Answer: Item {
        property string text: ""
        property bool markdown: true    // an error is plain text
        property bool live: false       // still being written: its half-done last line is made whole (AskClaudeMarkdown.js)
        property color color: Theme.text
        width: t.width
        height: body.implicitHeight
        Said {
            id: body
            topPadding: 4
            leftPadding: t.answerX
            textFormat: parent.markdown ? TextEdit.RichText : TextEdit.PlainText
            text: parent.markdown ? Md.html(parent.text, Theme, t.fontSize - 2, parent.live) : parent.text
            color: parent.color
            font.pixelSize: t.fontSize - 2
            // Links open in the browser, the web's alone (#5398): a bare "lwn.net" is an https:// one too
            onLinkActivated: link => t.openLink(link)
            HoverHandler { cursorShape: body.hoveredLink !== "" ? Qt.PointingHandCursor : Qt.IBeamCursor }
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: point => linkMenu.at(body, point.position)
            }
        }
    }

    Flickable {
        id: view
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        // A mouse drag selects text rather than scrolling (#1904); the touchpad (TouchScroll) and the wheel (below) scroll
        interactive: false
        // The newest stays in view as the conversation grows, unless you scrolled to read: then it stays where you are
        // until you scroll back. The view follows the end until Claude's answer begins, and then stops at the answer's
        // first line, so a long answer reads from its start instead of its end (#3704)
        property bool pinned: true
        function answerTop() {
            if (liveAnswer.visible) return liveAnswer.y
            const es = t.session.entries
            for (let i = es.length - 1; i >= 0 && es[i].kind !== "you"; i--)
                if (es[i].kind === "text") {
                    const it = entries.itemAt(i)
                    return it ? it.y : -1
                }
            return -1
        }
        function target() {
            const end = Math.max(0, contentHeight - height), a = answerTop()
            return a >= 0 ? Math.min(end, Math.max(0, a - 4)) : end
        }
        // Its own moves don't let go, nor the Flickable's: as the content grows it rounds contentY to a whole pixel
        // before the new height reaches us, against the grown target, which left the view unpinned and the ↓ shown
        // when a request and its answer came at once (#4953). Only you scrolling away from where it put the view does.
        property bool placing: false
        property real placedY: 0
        function toEnd() { placing = true; contentY = placedY = target(); placing = false }
        // The ↓ button's way back (#4953): a glide rather than a jump, from at most two screens above so a long way
        // back doesn't take long; pinned again once there, and the end taken again in case the thread grew meanwhile
        function glideToEnd() {
            const to = target(), from = contentY
            if (Math.abs(to - from) < 2) { toEnd(); return }
            contentY = Math.abs(to - from) > height * 2 ? to + (from < to ? -1 : 1) * height * 2 : from
            glide.to = to
            pinned = true   // the button fades at once, as the kit's does
            glide.restart()
        }
        NumberAnimation {
            id: glide
            target: view; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
            onFinished: { view.toEnd(); view.pinned = true }
        }
        onContentYChanged: if (!glide.running && !placing && !(pinned && Math.abs(contentY - placedY) < 1)) pinned = Math.abs(contentY - target()) <= 4
        onContentHeightChanged: if (pinned && !glide.running) toEnd()
        onHeightChanged: if (pinned) toEnd()
        TouchScroll { view: view; step: t.stepHeight }
        // Flickable's own wheel scrolling needs interactive: three steps a notch
        WheelHandler {
            target: null
            acceptedDevices: PointerDevice.Mouse
            onWheel: e => view.contentY = Math.max(0, Math.min(view.contentHeight - view.height,
                                                            view.contentY - e.angleDelta.y / 120 * 3 * t.stepHeight))
        }

        Column {
            id: col
            width: t.width
            spacing: 4
            bottomPadding: t.gap      // room under the last message, before the footer
            Repeater {
                id: entries
                model: t.session.entries
                Item {
                    id: entry
                    required property var modelData
                    required property int index
                    readonly property string kind: modelData.kind
                    width: t.width
                    // A request opens a new exchange: a little room above it after the first, and below it before Claude's part
                    readonly property int above: (kind === "you" && index > 0 ? t.gap : 0) + (heard.visible ? heard.height : 0)
                    height: above + (kind === "you" ? you.height + t.gap + (refs.visible ? refs.height + 6 : 0) : kind === "step" ? t.stepHeight
                                     : kind === "results" ? (results.visible ? results.height + t.gap : 0) : said.height + 6)
                    // A dictated request was sent unread (#3155): say it is what was heard, so a wrong word is seen as
                        // the dictation's, not yours
                    Text {
                        id: heard
                        visible: entry.kind === "you" && !!entry.modelData.heard
                        y: index > 0 ? t.gap : 0
                        x: t.width - t.youInset - 8 - width - 4
                        height: implicitHeight + 4
                        text: "Heard"
                        color: Theme.dim
                        font { family: Theme.font; pixelSize: t.fontSize - 5 }
                    }
                    Rectangle {
                        id: you
                        visible: entry.kind === "you"
                        y: entry.above
                        x: t.width - t.youInset - 8 - width     // 8 in from the box's right edge, as an answer from its left
                        width: youText.width
                        height: youText.implicitHeight + 20
                        radius: 10
                        color: t.youColor
                        Said {
                            id: youText
                            y: 10
                            // As wide as the text in one line, up to youShare: then it wraps
                            width: Math.min(implicitWidth, Math.round(t.width * t.youShare))
                            text: entry.kind === "you" ? entry.modelData.text : ""
                            color: Theme.title   // bright on the theme highlight (#3428)
                            font.pixelSize: t.fontSize - 2
                        }
                    }
                    // Its attachments (#4440): thumbnails (a click shows one big) and chips, under the bubble at its right
                    Kit.AppFileRefs {
                        id: refs
                        visible: entry.kind === "you" && files.length > 0
                        c: look
                        files: entry.kind === "you" && entry.modelData.files ? entry.modelData.files : []
                        width: Math.round(t.width * t.youShare)
                        x: t.width - t.youInset - 8 - width
                        y: you.y + you.height + 6
                        layoutDirection: Qt.RightToLeft
                    }
                    StepRow {
                        visible: entry.kind === "step"
                        x: t.inset - 4
                        glyph: entry.modelData.glyph || ""
                        text: entry.modelData.text || ""
                        phase: entry.modelData.state || "done"
                    }
                    AskClaudeResults {
                        id: results
                        x: t.cardX
                        y: 4
                        width: t.cardW
                        active: entry.kind === "results"
                        from: active ? entry.modelData.from : 0
                        to: active ? entry.modelData.to : 0
                        player: player
                        fontSize: t.fontSize
                        session: t.session
                    }
                    Answer {
                        id: said
                        visible: entry.kind === "text" || entry.kind === "error"
                        text: visible ? entry.modelData.text || "" : ""   // || "": a window's, as it closes (#4502)
                        markdown: entry.kind === "text"
                        color: entry.kind === "error" ? Theme.warning : Theme.text
                    }
                }
            }
            StepRow {
                visible: t.thinking
                x: t.inset - 4
                thinking: true
                text: "Thinking…"
                phase: "run"
            }
            Answer {
                id: liveAnswer
                visible: t.session.live !== ""
                text: t.session.live.trim()
                live: true
            }
            // The running turn's cards as Claude adds them; at its end they move under its answer (a "results" entry)
            Item {
                visible: liveResults.visible
                width: t.width
                height: liveResults.height + t.gap
                AskClaudeResults {
                    id: liveResults
                    x: t.cardX
                    y: 4
                    width: t.cardW
                    active: t.session.busy
                    from: t.session.turnAt
                    player: player
                    fontSize: t.fontSize
                    session: t.session
                }
            }
            // Claude's card for a short request (Enter and Esc in the field answer it): a little inside your request's
            // box's edges (its border would stand out beside the box), with room above and below
            Item {
                visible: t.session.pendingCard
                width: t.width
                height: confirmCard.height + 2 * t.gap + 6
                AskClaudeConfirm {
                    id: confirmCard
                    x: 4
                    y: t.gap + 6
                    width: t.width - 2 * x
                    card: t.session.card
                    fontSize: t.fontSize
                }
            }
        }
    }
    // More below: the last lines fade out, so a cut-off answer reads as one that goes on
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: t.fadeH
        visible: view.contentY < view.contentHeight - view.height - 1
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(t.fadeColor.r, t.fadeColor.g, t.fadeColor.b, 0) }
            GradientStop { position: 1; color: t.fadeColor }
        }
    }
    // The round ↓ of the kit's threads (ClaudeToEnd, #4948), with this thread's own follow state: shown while you read
    // back (not pinned), a click glides back to where the view follows, the answer's first line or the end (#4953)
    QtObject {
        id: followView
        readonly property bool pinned: view.pinned
        readonly property int count: t.session.entries.length
        readonly property real contentHeight: view.contentHeight
        readonly property real height: view.height
    }
    Kit.ClaudeToEnd {
        c: look
        // ClaudeFollow's shape: on, and a view with count, contentHeight and height (a Flickable has no count). The
        // names are kept apart from the Flickable's id, which the follow's own `view` would hide
        follow: QtObject {
            readonly property bool on: followView.pinned
            readonly property QtObject view: followView
        }
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 10
        onClicked: view.glideToEnd()
    }
}
