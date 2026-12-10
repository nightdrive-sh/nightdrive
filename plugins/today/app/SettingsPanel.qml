import QtQuick
import Quickshell
import qs
import qs.kit

// Today's settings (⌘, and `today settings`): the morning invitation (its default rule, muted or not: `nightdrive rules
// mute default:today.morning`, as Settings › Notifications would), Claude's suggestions on a light day, and how few
// tasks make a day light (today set …, lib/settings.py). Saved on Return or Save; the review is read again after.
// Kit parts in today's style, as Files' Print panel (#4927, #4973): the light day's count an AppStepper (↑ ↓, − +), r a
// cap, the problem an AppNote, the answers large AppButtons with their keys as caps.
AppPanel {
    id: root
    required property QtObject store
    property string problem: ""
    signal done()
    cardWidth: 520
    onOutsideTapped: done()

    function load() {
        const s = store.data && store.data.settings || { invite: true, suggest: true, few: 3 }
        invite.on = s.invite !== false; suggest.on = s.suggest !== false; few.text = String(s.few)
        problem = ""
        few.input.forceActiveFocus(); few.input.selectAll()
    }
    onVisibleChanged: if (visible) load()

    function save() {
        const n = few.text.trim()
        if (!few.ok) { problem = "A light day: a whole number of tasks, 0 to 20"; return }
        const s = store.data && store.data.settings || {}
        const nd = Quickshell.env("HOME") + "/.local/bin/nightdrive"
        if (invite.on !== (s.invite !== false))
            Quickshell.execDetached([nd, "rules", invite.on ? "unmute" : "mute", "default:today.morning"])
        // Both in one command: two side by side each wrote the file and one change was lost (#4796)
        let set = []
        if (suggest.on !== (s.suggest !== false)) set = set.concat(["suggest", suggest.on ? "on" : "off"])
        if (+n !== s.few) set = set.concat(["few", n])
        if (set.length) Quickshell.execDetached([store.today, "set"].concat(set))
        done()
        reloadLater.start()
    }
    // The commands above run on their own: read the review once they have written
    Timer { id: reloadLater; interval: 600; onTriggered: root.store.reload() }

    Text {
        text: "Today's settings"
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
    }
    AppCheck {
        id: invite
        c: root.c
        label: "Invite me in the morning: a notification on the day's first unlock"
        onAccepted: root.save()
    }
    AppCheck {
        id: suggest
        c: root.c
        label: "On a light day, Claude suggests what to do from your open tasks"
        onAccepted: root.save()
    }
    AppStepper {
        id: few
        c: root.c
        width: Math.min(220, parent.width)
        from: 0; to: 20
        label: "A light day has fewer than"; hint: "tasks due"
        onAccepted: root.save(); onEscaped: root.done()
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "Claude gets your tasks and today's events only as Settings › Claude › Access lets it read them, and no mail."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption; lineHeight: 1.3
    }
    // "Once a day; r asks again", the key a cap as the window's other hints have it
    Row {
        spacing: 6
        Text { anchors.verticalCenter: parent.verticalCenter; text: "Once a day;"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption }
        KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "r"; capSize: 18 }
        Text { anchors.verticalCenter: parent.verticalCenter; text: "asks again"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption }
    }
    AppNote {
        visible: root.problem !== ""
        width: parent.width
        c: root.c
        closable: false
        text: root.problem
    }
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "check"; label: "Save"; cap: "⏎"
            onClicked: root.save()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.done()
        }
    }
}
