import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A task in a list: a thick row with room around it. Its status mark (StatusMark: a click on its ring ticks it off), the title
// alone on the top line, and under it when it's due, its number (a click copies it) and type, then Claude's last line or the note's first (Status.subline); a
// task with tasks in it says how many are done; a high priority has a flag, a type its chip (KindChip, #3898). A click
// opens its page. One Claude said is done (ready, #4054) has a Done button at its end: you check it and tick it off;
// one whose branch waits to land (#4066), Try and Land. In the list views (#4120, #4175) its count of inner tasks is a chip
// that opens its open ones under it, indented (depth), and one whose task isn't in the view says which it is in.
Item {
    id: line
    required property var c
    required property var task
    required property var st          // Status.state
    property var inner: ({ total: 0, done: 0 })
    property bool selected: false
    property bool marked: false       // the keys' place while they are in the sidebar (AppRow)
    property bool checked: false      // marked for Ask, Ctrl D and d (Marks, #3928): the kit's bar
    property bool cut: false          // cut by x, until p moves it (CutTasks, #4125): faded, as Files' cut files
    property bool reordering: false   // a drag moves it in the list: fainter still
    opacity: reordering ? 0.45 : cut ? 0.5 : 1
    property bool active: false       // the keys are in the list: the picked row has the kit's frame
    property bool showList: false     // a view that mixes projects names the task's
    property var look: ({})           // its project's icon and colour (ProjectTag, #3882)
    property real now: 0              // TaskList's clock: how long a working session has worked (#3899)
    property var mover: null          // Reorder: in a project or Today, a row is dragged among those due when it is
    property int row: -1              // its index in the list, for the mover
    property var dragOut: null        // TaskDrag: out of the window, the task as a line of text
    property bool strike: true        // a done title is struck through, but not in Done, where every row is done (#3948)
    property string dueText: task.due_label || ""   // the due as the view shows it (Status.dueText, #3923)
    signal opened()
    signal copyNumber()               // its number chip was clicked (NumberChip)
    signal openNumber(int n)          // a Waiting for #N's chip (#4369)
    signal toggleMark()               // Ctrl-click
    signal markTo(bool add)           // ⇧-click, ⌘⇧-click: the rows from the anchor to it
    signal markDone()                 // the ready row's Done (#4054), and a click on its mark (#4275)
    signal tryIt(Item anchor)         // the Try of a row whose branch waits to land (#4066), its menu under anchor
    signal land(string repo)          // and its Land: repo "" or the one its button names (#4212)
    property bool seeable: false      // Needs you's row of a reply or a broken turn: Seen takes it out (#4941)
    signal seen()
    property bool landing: false      // its Land runs: the button turns
    property int depth: 0             // under its task (Nest.nest, #4120): indented
    property int nested: 0            // its open tasks inside: its count is a chip that opens or closes them
    property bool expanded: false
    signal toggleInner()
    readonly property real indent: depth * 34
    // A narrow row keeps its title's room (#4386): Try is its glyph alone, its word in the tip
    readonly property bool tight: width < 700
    // The state's words under the title. A narrow row waiting to land has its word on its button already, so the line
    // says only the repo it lands in, where the word names one (#4386), and leaves the rest to the chips
    readonly property string stateWords: {
        const k = Status.kindLabel(task, st)
        const ls = st.kind === "land" && tight ? Status.lands(task) : []
        if (ls.length !== 1) return k
        const r = ls[0].repo || ""
        return r && (ls[0].land_word || "").endsWith(" · " + r) ? r : ""
    }
    // Its task, where that isn't in the view (Nest.nest): "In #4061 Companion …"
    readonly property string insideText: {
        const p = task.inside
        if (!p) return ""
        const t = p.title.length > 40 ? p.title.slice(0, 39).trim() + "…" : p.title
        return "In " + (p.number ? "#" + p.number + " " : "") + t
    }

    readonly property bool repeats: !!task.repeat && !task.done     // lib/repeat.py's rule (#4181)
    // Two lines when there is something to say under the title, else one: a list of bare titles stays light
    readonly property bool twoLines: Status.subline(task, st) !== "" || st.kind !== "" || showList || inner.total > 0
                                     || dueText !== "" || insideText !== "" || chip.visible || kindChip.visible
    // Its buttons on a line of their own under the meta line, the row taller for them, when at its end they would take
    // the title's room: two or three Land buttons, each naming its repo, lay over the title and the meta line (#5160).
    // At the end while they take 40 % of the row at most, or half of it where that leaves the text 200 px (Try and one
    // Land at 720)
    readonly property real textLeft: mark.x + mark.width + 12
    readonly property real textRoom: width - textLeft - 40
    readonly property real actionsWidth: {
        let sum = 0, n = 0
        for (const b of actions.children)
            if (b.visible && b.width > 0) { sum += b.width; n++ }
        return sum + Math.max(0, n - 1) * actions.spacing
    }
    readonly property bool stacked: actions.visible && actionsWidth > Math.max(0.4 * textRoom, Math.min(0.5 * textRoom, textRoom - 200))
    // Where stacked buttons start, and the row's height from it, not from actions.y: that one is centred in the row's
    // height while not stacked, and read from it as the row turned stacked, the row kept its old height (a loop)
    readonly property real stackTop: second.y + second.height + 12
    implicitHeight: stacked ? stackTop + actions.height + 17 : twoLines ? 80 : 58

    // The kit's row ground (AppRow), as Files and Mail have it: the picked row's colour and, while the keys move, its
    // frame; the pointer's colour waits after a key. Inset, as the rows have room around them.
    AppRow {
        id: ground
        c: line.c
        anchors.fill: parent
        // The sides' room as the top's (Jari, #3881): the ring is 17 px under the top edge (y 16 + 4 in its box, less 3), so
        // the ground starts 17 px before the ring (x 40) and ends 17 px after the text (40 from the right)
        anchors.leftMargin: 23 + line.indent; anchors.rightMargin: 23
        anchors.topMargin: 3; anchors.bottomMargin: 3
        selected: line.selected
        marked: line.marked
        checked: line.checked
        active: line.active
        alsoHovered: rowHover.hovered && ground.contains(ground.mapFromItem(line, rowHover.point.position))
        // No fade on its colour, as AppRow has none: the frame came at once and the fill after it (Jari, #3881)
    }

    // The row's buttons and chips are drawn over the ground, not in it, and their HoverHandlers took its hover: on Done
    // the row went dark (#4401). This one, their ancestor, stays hovered over them; the ground lights only where it is
    HoverHandler { id: rowHover }

    StatusMark {
        id: mark
        c: line.c
        x: 36 + line.indent; y: 16               // 2 px over the title's centre: the ring sits with its letters' bodies
        kind: line.st.kind
        done: line.task.done
        inner: line.inner                   // its tasks inside: the ring in segments, filled as they are done (#4279)
        clickable: true
        onToggled: line.markDone()          // the ring ticks it off, as Ctrl D; Ready's ball is its Done (#4275)
    }

    Row {
        id: top
        anchors.left: mark.right; anchors.leftMargin: 12
        anchors.right: actions.visible && !line.stacked ? actions.left : parent.right
        anchors.rightMargin: actions.visible && !line.stacked ? 16 : 40
        y: 18
        spacing: 10
        // The title has the line to itself: it is what a row is read by, and in a narrow window the number and type
        // after it cut it short (#4292), so they are on the line under it, by the inner tasks' chip
        Text {
            id: title
            width: Math.min(implicitWidth, top.width - (stepsChip.visible ? stepsChip.width + top.spacing : 0)
                                                     - (topRepeat.visible ? topRepeat.width + top.spacing : 0)
                                                     - (flag.visible ? flag.width + top.spacing : 0))
            anchors.verticalCenter: parent.verticalCenter
            text: line.task.title
            elide: Text.ElideRight
            font.family: line.c.font
            font.pixelSize: Theme.size.lead
            font.weight: Theme.weight.medium
            font.strikeout: line.task.done && line.strike
            color: line.task.done ? line.c.dim : line.c.title
        }
        // Steps of yours not ticked (#4205): a command to run before its Done
        StepsChip {
            id: stepsChip
            c: line.c
            task: line.task
            anchors.verticalCenter: parent.verticalCenter
        }
        // A repeating task's mark (#4181) when no due is under the title to go with
        Text {
            id: topRepeat
            visible: line.repeats && line.dueText === ""
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("repeat")
            font.family: Icons.familyLight; font.pixelSize: 14
            color: line.c.dim
        }
        // A high priority's flag (DuePanel, !) with the title's other marks, not alone at the row's end: there it sat
        // on the title's line, higher than Done's centre and 16 px from it (#4385)
        Text {
            id: flag
            visible: line.task.priority === "high" && !line.task.done
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("flag")
            font.family: Icons.familyLight; font.pixelSize: 14
            color: line.c.accent
        }
    }

    // The row's buttons at its end. Done for a task Claude said is done (#4054): one press, as x and the page's Done. A
    // soft ground of the theme colour, as the row's chips and its Ready: the plain pill's grey ground and edge looked
    // foreign in the row (#4064). Try and Land for one whose branch waits to land (#4066): the run ended without asking,
    // and these wait here for as long as it takes; Land (its word, "Land in dev") lands it and leaves it Ready. A plan
    // ready (#4121) has Accept plan in Done's place: the task stays open as an effort, out of Needs you. Seen (#4941) for
    // a reply or a turn that broke off in Needs you: out of it until the next turn, the task left as it is. A Flow, so
    // stacked under the meta line (line.stacked) they wrap in a narrow window; at the end it is their width, one line
    Flow {
        id: actions
        visible: !line.task.done && (line.st.kind === "ready" || line.st.kind === "land" || line.st.kind === "plan" || line.seeable)
        width: line.stacked ? line.textRoom : Math.ceil(line.actionsWidth) + 1
        x: line.stacked ? line.textLeft : line.width - 40 - width
        y: line.stacked ? line.stackTop : Math.round((line.height - height) / 2)
        spacing: 8
        AppButton {
            id: tryButton
            visible: line.st.kind === "land" && line.task.to_try !== false    // none for documentation alone (#4187)
            c: line.c
            quiet: true
            glyph: "flask-conical"
            label: line.tight ? "" : "Try"
            tip: (line.tight ? "Try: " : "") + "Try the change beside the live one"
            keys: "t"
            onClicked: line.tryIt(tryButton)
        }
        // One Land per repo whose branch waits (#4212: a run with worktrees in two repos), its word naming the repo;
        // a landed one is gone from lands. Ctrl L is the first's. A lone one leaves its repo to the line under the title,
        // which says it already ("Land in main · nightdrive-companion?"): the whole word took the title's room and
        // the row's end (#4386); the tip still names it
        Repeater {
            id: landButtons
            model: line.st.kind === "land" ? Status.lands(line.task) : []
            AppButton {
                required property var modelData
                required property int index
                c: line.c
                tinted: true
                busy: line.landing
                glyph: line.landing ? "loader-circle" : "git-merge"
                label: {
                    const w = modelData.land_word || "Land", tail = " · " + (modelData.repo || "")
                    return landButtons.count === 1 && modelData.repo && w.endsWith(tail) ? w.slice(0, -tail.length) : w
                }
                tip: "Land its branch" + (modelData.repo ? " of " + modelData.repo : "") + ": the task is in Review then"
                keys: index === 0 ? "Ctrl L" : ""
                onClicked: line.land(modelData.repo || "")
            }
        }
        AppButton {
            visible: line.seeable
            c: line.c
            tinted: true
            glyph: "eye"
            label: line.tight ? "" : "Seen"
            tip: (line.tight ? "Seen: " : "") + "Out of Needs you until its next reply; the task stays open"
            keys: "Ctrl ⇧D"
            onClicked: line.seen()
        }
        AppButton {
            visible: line.st.kind === "ready"
            c: line.c
            tinted: true
            glyph: "check"
            label: "Done"
            tip: "Mark it done"
            keys: "Ctrl D"
            onClicked: line.markDone()
        }
        AppButton {
            visible: line.st.kind === "plan"
            c: line.c
            tinted: true
            glyph: "list-checks"
            label: "Accept plan"
            tip: "Keep it open until its tasks inside are done"
            keys: "Ctrl D"
            onClicked: line.markDone()
        }
    }

    // The note's preview ends by the title's end or about 75 letters, whichever is further (Jari, #3923): on a wide
    // screen a line across the whole row is hard to read. A narrow one has less room than that and is as it was
    FontMetrics { id: small; font.family: line.c.font; font.pixelSize: Theme.size.body }
    readonly property real sublineEnd: Math.max(title.width, 75 * small.averageCharacterWidth)

    Row {
        id: second
        anchors.left: top.left
        anchors.right: actions.visible && !line.stacked ? actions.left : parent.right
        anchors.rightMargin: actions.visible && !line.stacked ? 16 : 40
        anchors.top: top.bottom; anchors.topMargin: 9
        spacing: 10
        // What stays on the line whole: the due and the chips. On a short line the note's words (rest) go first, then the
        // name of the task it is in (inside), the state's words (what) and last the project's name, so nothing runs
        // under the row's buttons (#4386: a long "Land in main · repo?") and no chip out of the row (#5912)
        readonly property real keeps: (waitsFor.visible ? waitsFor.width + spacing : 0)
                                      + (innerChip.visible ? innerChip.width + spacing : 0)
                                      + (chip.visible ? chip.width + spacing : 0)
                                      + (kindChip.visible ? kindChip.width + spacing : 0)
                                      + (due.visible ? due.width + 2 * spacing + 6 : 0)
        readonly property real named: keeps + (project.visible ? project.width + 2 * spacing + 6 : 0)
        readonly property real fixed: named + (inside.visible ? inside.width + 2 * spacing + 6 : 0)
        // The chips' place on the line, by the font and not by rest's height: a Text with no width left has none, and
        // the chips rose above the line (#5912)
        function chipY(h) { return Math.round((Math.ceil(small.height) - h) / 2) }
        // When it's due first, under the title (Jari, #3875): read with the title, not at the far end of a wide row. A
        // repeating task's mark after it (#4181); where the view's heading says the day, after the title (topRepeat)
        Row {
            id: due
            visible: dueWords.visible
            spacing: 5
            Text {
                id: dueWords
                visible: text !== ""
                text: line.dueText
                font.family: line.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                color: line.task.overdue ? line.c.danger : /^Today/.test(line.task.due_label || "") ? line.c.primary : line.c.dim   // today in the theme's colour (#3885)
            }
            Text {
                id: repeatMark
                visible: line.repeats
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("repeat")
                font.family: Icons.familyLight; font.pixelSize: 13
                color: dueWords.color
            }
        }
        Text {
            visible: due.visible && (project.visible || line.afterTag)
            text: "·"
            font.family: line.c.font; font.pixelSize: Theme.size.body
            color: line.c.faint
        }
        ProjectTag {
            id: project
            c: line.c
            visible: line.showList && name !== ""
            name: line.task.list || ""
            look: line.look
            room: Math.max(40, second.width - second.keeps - second.spacing - 6)
        }
        Text {
            visible: project.visible && (inside.visible || line.afterTag)
            text: "·"
            font.family: line.c.font; font.pixelSize: Theme.size.body
            color: line.c.faint
        }
        Text {
            id: inside
            // Its title elides in what the rest of the line leaves; with no room for a word of it, it isn't there
            readonly property real room: second.width - second.named - second.spacing - 6
                                         - (what.text !== "" ? what.implicitWidth + second.spacing : 0)
            visible: text !== "" && room >= Math.min(implicitWidth, 90)
            width: Math.max(0, Math.min(implicitWidth, room))
            elide: Text.ElideRight
            maximumLineCount: 1
            text: line.insideText
            font.family: line.c.font; font.pixelSize: Theme.size.body
            color: line.c.dim
        }
        Text {
            visible: inside.visible && line.afterTag
            text: "·"
            font.family: line.c.font; font.pixelSize: Theme.size.body
            color: line.c.faint
        }
        Text {
            id: what
            // Not a lone "…": too short for a few letters it gives its room to the chips, and the Land button's tip
            // names the repo (#4386)
            visible: text !== "" && second.width - second.fixed - second.spacing >= Math.min(implicitWidth, 60)
            width: Math.max(0, Math.min(implicitWidth, second.width - second.fixed - second.spacing))
            elide: Text.ElideRight
            maximumLineCount: 1
            // An effort's state is its count (#4121): the count's chip, where it shows, says it already
            // Waiting for's numbers are chips of their own (waitsFor), after the words
            text: [line.st.kind === "effort" && innerChip.visible || line.st.kind === "waits" ? "" : line.stateWords,
                   line.st.kind === "working" || line.st.kind === "background" ? Status.duration(line.st.since, line.now) : "",
                   line.inner.total && !innerChip.visible && !Status.saysCount(line.st) ? line.inner.done + "/" + line.inner.total : ""].filter(x => x).join("  ·  ")
            font.family: line.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: line.st.kind === "asking" ? line.c.danger : line.st.kind === "permission" ? line.c.warning
                 : line.st.kind !== "effort" && line.st.kind !== "background" && Status.kindLabel(line.task, line.st) ? line.c.primary : line.c.dim   // an effort waits for nobody (#4121)
        }
        // The number (a click copies it) and type, before the inner tasks' chip and the note's line (#4292): the
        // three chips the same size, levelled with the line's words, as the Row puts them at its top
        NumberChip {
            id: chip
            c: line.c
            y: second.chipY(height)
            number: line.task.number || 0
            onCopy: line.copyNumber()
        }
        KindChip {
            id: kindChip
            c: line.c
            y: second.chipY(height)
            kind: line.task.kind || ""
        }
        InnerChip {
            id: innerChip
            c: line.c
            y: second.chipY(height)
            visible: line.nested > 0 && line.inner.total > 0
            done: line.inner.done; total: line.inner.total
            open: line.expanded
            onToggled: line.toggleInner()
        }
        // Waiting for #N (#4369) after the row's own number and type, so its chips don't read as one list with them
        WaitsFor {
            id: waitsFor
            c: line.c
            y: second.chipY(height)
            numbers: line.st.kind === "waits" ? line.st.waitsFor : []
            onOpen: n => line.openNumber(n)
        }
        Text {
            id: rest
            width: Math.max(0, Math.min(line.sublineEnd - x, parent.width - (what.visible ? what.width + parent.spacing : 0)
                                            - second.fixed))
            text: Status.subline(line.task, line.st)
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            font.family: line.c.font; font.pixelSize: Theme.size.body
            color: line.c.dim
        }
    }

    readonly property bool afterTag: what.visible || waitsFor.visible || chip.visible || kindChip.visible || innerChip.visible || rest.text !== ""

    // A tap on the row's buttons is theirs alone (#4065): their TapHandler only watches the press, as the row's does,
    // so the row saw the same click and opened the task's page over the list Done had just changed
    function onDone(point) {
        if (mark.takes(line, point.position)) return true      // the mark's click, a checkbox (#4275)
        if (!actions.visible) return false
        const p = actions.mapFromItem(line, point.position)
        return actions.contains(p)
    }
    TapHandler { acceptedModifiers: Qt.NoModifier; onTapped: if (!line.onDone(point)) line.opened() }
    // Ctrl-click marks or lets go of it, ⇧-click marks the rows from the anchor to it, ⌘⇧-click beside the marks
    // (Marks, #3928), as in Files (FileRow.qml): not ⌘-click, which is Hyprland's window drag, so Ctrl is the physical
    // key. One handler for every modifier, as acceptedModifiers wants them exact and ⌘⇧ comes as Meta.
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: {
            if (line.onDone(point)) return
            const m = point.modifiers
            if (m & Qt.ShiftModifier) line.markTo((m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0)
            else if (m & Qt.ControlModifier) line.toggleMark()
        }
    }
    // With the mouse or touchpad: a touch screen's drag scrolls the list. In a project or Today a row moves up or down
    // among those due when it is (Reorder); out of the window any row goes on as the desktop's drag, a line of text
    // for Claude in a terminal (TaskDrag.qml, #3881), and a move begun is dropped. The list mustn't take the drag over
    // once it has started
    DragHandler {
        id: drag
        target: null
        enabled: line.dragOut !== null
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        grabPermissions: PointerHandler.TakeOverForbidden
        cursorShape: Qt.ClosedHandCursor
        property bool moving: false
        onActiveChanged: {
            if (active) {
                line.dragOut.prepare(line.task)
                moving = line.mover !== null && line.mover.movable(line.row)
                if (moving) line.mover.start(line.row)
            } else {
                // Dropped on a project in the sidebar it goes there, and the reorder begun is dropped
                if (line.dragOut.drop(line.task)) { if (moving) line.mover.cancel() }
                else if (moving) line.mover.end()
                moving = false
                line.dragOut.release(line)
            }
            line.reordering = active && moving
        }
        onCentroidChanged: {
            if (!active) return
            const p = centroid.scenePosition, w = line.Window.window
            if (w && (p.x < 0 || p.y < 0 || p.x >= w.width || p.y >= w.height)) {
                if (moving) { line.mover.cancel(); moving = false; line.reordering = false }
                line.dragOut.leave()
                line.dragOut.start(line, line.task)
            } else {
                line.dragOut.over(p, line.task)
                if (moving) line.mover.over(p)
            }
        }
    }
}
