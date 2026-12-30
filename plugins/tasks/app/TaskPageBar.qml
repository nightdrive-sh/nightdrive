import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// The top of a task's page (TaskPage): back to the list, or the logo in a window of its own, on the left; the buttons on
// the right. What they do is the page's signals.
Item {
    id: bar
    required property var page
    readonly property Item tryItem: tryButton          // where the menus of Try, the account and Ask hang from
    readonly property Item accountItem: accountButton
    readonly property Item askItem: askButton
    implicitHeight: backButton.height

    // Starting a run (#4004): the pressed button's own glyph becomes the list's working mark and turns in its place,
    // on Spin's shared clock, until the button is Stop. Not a mark beside it (#3925): the row of buttons stayed
    // put only if nothing came or went. Held at least 800 ms, so a quick start doesn't flicker.
    property string shownStart: ""
    readonly property string startKind: page.startKind
    onStartKindChanged: if (startKind) { shownStart = startKind; holdStart.restart() } else if (!holdStart.running) shownStart = ""
    Timer { id: holdStart; interval: 800; onTriggered: if (!bar.startKind) bar.shownStart = "" }
    readonly property string turning: page.st.running ? "" : shownStart
    // Counted in Spin.users once at most, as StatusMark's marks are, so the clock runs only while it turns
    property bool spinCounted: false
    function countSpin(on) { if (on !== spinCounted) { spinCounted = on; Spin.users += on ? 1 : -1 } }
    onTurningChanged: countSpin(turning !== "")
    Component.onDestruction: countSpin(false)
    // A turn running inside Tasks: Stop; a terminal showing the session: Go to session
    readonly property string workLabel: page.st.running ? "Stop" : page.st.address ? "Go to session" : page.task.session ? "Continue" : "Do task"
    // The bar's buttons with their labels don't fit beside Back (its chevron and a few letters, 160 px): they show
    // their glyphs alone, the main one (Stop, Do task) excepted, rather than lying over Back (Jari, #4438). From each
    // button's fullWidth, its width with the label, so dropping the labels doesn't undo the measure
    readonly property real fullSum: {
        let sum = 0, n = 0
        for (const b of barButtons.children)
            if (b.visible && b.fullWidth !== undefined) { sum += b.fullWidth; n++ }
        return sum + Math.max(0, n - 1) * barButtons.spacing
    }
    readonly property bool crowded: !page.narrow && fullSum > width - 2 * page.side - 160
    // A narrow page's other buttons are glyphs already: with all of them there (Try, Land, the terminal) the main one is
    // too, rather than lying over Back's chevron (#4648)
    readonly property bool tight: page.narrow
        && fullSum > width - 2 * page.side - (page.backShown ? backButton.implicitHeight + 2 : 0)

    AppButton {
        large: true
        id: backButton
        visible: page.backShown
        c: page.c
        x: page.side - (label ? 15 : 7)      // its glyph over the title's first letter
        quiet: true
        glyph: "chevron-left"
        glyphSize: label ? 15 : 22       // alone in a small window, the chevron is the whole button: bigger (Jari, #3881)
        label: page.narrow ? "" : page.backTo
        // Up to the buttons on the right, 12 px short of them: a long project name ends in an ellipsis rather than
        // lying under Stop (#4438)
        maxWidth: Math.max(implicitHeight, barButtons.x - x - 12)
        onClicked: page.back()
    }
    // A task's own window has no sidebar to say whose it is: the logo in Back's place, as big as the sidebar's (#4636).
    // Only where the buttons leave it room: it takes none from them
    AppTitle {
        visible: !page.backShown && x + width + 16 <= barButtons.x
        c: page.c
        text: "Tasks"
        x: page.side
        anchors.verticalCenter: backButton.verticalCenter
    }
    Row {
        id: barButtons
        anchors.right: parent.right; anchors.rightMargin: page.side
        anchors.verticalCenter: backButton.verticalCenter
        spacing: 10
        // The Claude account Do task and Ask's Create plan start the session on (#3895), with more than one
        AppButton {
            id: accountButton
            large: true
            compact: bar.crowded
            visible: page.picksAccount && !page.task.done
            c: page.c
            quiet: true
            glyph: "bot"
            label: page.narrow ? "" : page.account
            tip: "Claude account: " + page.account
            onClicked: page.pickAccount()
        }
        AppButton {
            large: true
            compact: bar.tight
            c: page.c
            // Not when Land or Accept plan is what the page leads to (#4066, #4121), nor while Claude goes on by itself (#6345)
            strong: ["land", "plan", "background"].indexOf(page.st.kind) < 0
            quiet: !strong
            glyph: bar.turning === "do" ? "loader-circle" : page.st.running ? "square" : page.st.address ? "square-arrow-out-up-right" : "play"
            glyphRotation: bar.turning === "do" ? Spin.angle : 0
            label: bar.workLabel
            enabled: !page.task.done || !!page.st.running
            onClicked: page.work()
        }
        // What the window doesn't do: the session in a terminal (T), once it has one and no turn runs here
        AppButton {
            large: true
            compact: bar.crowded
            visible: !!page.task.session && !page.st.address
            c: page.c
            quiet: true
            glyph: "square-terminal"
            label: page.narrow || !page.wide ? "" : "Terminal"
            enabled: !page.st.running
            onClicked: page.terminal()
        }
        // Ask (#3918): Create plan first (#3980: it was a button of its own here), then ready questions to Claude
        // about it, answered in the thread without starting the work. A plan starting turns its glyph (#4004)
        AppButton {
            id: askButton
            large: true
            compact: bar.crowded
            visible: !page.task.done
            c: page.c
            quiet: true
            glyph: bar.turning === "plan" ? "loader-circle" : "message-circle-question"
            glyphRotation: bar.turning === "plan" ? Spin.angle : 0
            label: page.narrow ? "" : "Ask"
            enabled: !page.st.running && !page.st.address
            onClicked: page.ask()
        }
        // Later, as the notification's: an hour on, or tomorrow for a day without a time (z). Before Try and Land, so the waiting task's Try, Land and Done sit together at the end (#4123)
        AppButton {
            large: true
            compact: bar.crowded
            visible: !page.task.done
            c: page.c
            quiet: true
            glyph: "alarm-clock"
            label: page.wide ? "Later" : ""
            onClicked: page.later()
        }
        // Try (#3913): the change in its worktree, before it lands: the app's second window, a terminal there
        AppButton {
            id: tryButton
            large: true
            compact: bar.crowded
            visible: page.trial.length > 0
            c: page.c
            quiet: true
            glyph: "flask-conical"
            label: page.narrow ? "" : "Try"
            tip: "Try the change beside the live one"
            keys: "t"
            onClicked: page.tryIt()
        }
        // Land (#4066): while its worktree's branch has commits waiting to land, for as long as it takes (the run ends
        // without asking). Strong once its session has ended: what the page leads to then. The word is the project's
        // One per repo whose branch waits (#4212); Ctrl L is the first's. The word without its repo (" · dotfiles"), which
        // took half the bar with two of them (Jari, #4438): the tip names it
        Repeater {
            model: page.task.done ? [] : Status.lands(page.task)
            AppButton {
                required property var modelData
                required property int index
                large: true
                compact: bar.crowded
                c: page.c
                strong: page.st.kind === "land"
                quiet: !strong
                busy: page.landing
                glyph: page.landing ? "loader-circle" : "git-merge"
                readonly property string word: {
                    const w = modelData.land_word || "Land", tail = " · " + (modelData.repo || "")
                    return modelData.repo && w.endsWith(tail) ? w.slice(0, -tail.length) : w
                }
                label: page.narrow ? "" : word
                tip: (page.narrow || bar.crowded ? word + (modelData.repo ? " · " + modelData.repo : "") + ": "
                                  : modelData.repo ? modelData.repo + ": " : "") + (modelData.to_land || 0)
                     + ((modelData.to_land || 0) === 1 ? " commit" : " commits") + " to land; then it is in Review"
                keys: index === 0 ? "Ctrl L" : ""
                enabled: !page.st.running
                onClicked: page.land(modelData.repo || "")
            }
        }
        // Seen (#4941): beside Done, for a reply or a turn that broke off still in Needs you (a reply opened with the
        // window in front is read at once; a failed turn waits for this): out of it until the next turn, still open
        AppButton {
            large: true
            compact: bar.crowded
            visible: Status.seeable(page.task, page.st, page.now)
            c: page.c
            quiet: true
            glyph: "eye"
            label: page.narrow ? "" : "Seen"
            tip: (page.narrow ? "Seen: " : "") + "Out of Needs you until its next reply; the task stays open"
            keys: "Ctrl ⇧D"
            onClicked: page.seen()
        }
        AppButton {
            large: true
            compact: bar.crowded
            c: page.c
            // Claude said it is done (#4054): Done is what the page leads to, your check's tick. A plan ready (#4121)
            // has Accept plan in its place: the task stays open as an effort, whose Done comes back here
            readonly property bool plan: Status.planReady(page.task, page.st)
            strong: page.st.kind === "ready" || plan
            quiet: !strong
            glyph: page.task.done ? "rotate-ccw" : plan ? "list-checks" : "check"
            label: page.narrow ? "" : page.task.done ? "Open again" : plan ? "Accept plan" : "Done"
            tip: plan ? "Keep it open until its tasks inside are done" : page.task.done ? "Open it again" : "Mark it done"
            keys: "Ctrl D"
            onClicked: page.toggleDone()
        }
    }
}
