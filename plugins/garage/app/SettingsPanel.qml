import QtQuick
import qs
import qs.kit

// A VM's settings (⌘,): its memory, CPUs and disk, the ISO in its drive, its ssh user, whether the clipboard is
// shared with it, and deleting it. They change while it is stopped (garage-ctl set, one call each for what changed), but for
// the user, which only ssh's config reads, and the clipboard, which the overlay asks about each time (lib/clip.sh); while it runs the rest show, and a click on what would change them says why it can't. The disk only grows, and the guest's root with it at its next start (lib/firstboot.sh: grow_creds): the line under the fields says so.
// The display has no setting: SDL gives the guest its window's size, and its scale is the guest's own (Nightdrive's:
// Settings › Display, hypr/vm-display.lua). Kit parts in today's style, as Files' Print panel (#4927, #4972): the sizes
// AppSteppers, the problem an AppNote, the answers AppButtons with their keys as caps.
AppPanel {
    id: root
    required property QtObject ctl
    property var vm: null
    property bool stopped: false
    property string problem: ""         // what is wrong with what was typed: the panel stays open
    signal done()
    signal deleteVm()
    cardWidth: 600            // room for Delete machine…'s name beside the answers
    // The panel is the window's size: below this the card is narrow (#2030), the fields share its width instead of
    // keeping their fixed ones, and Choose…, Eject and Delete machine… become their glyphs
    readonly property bool narrow: width < 520
    onOutsideTapped: done()

    function load() {
        if (!vm) return
        mem.text = String(vm.mem / 1024); cpus.text = String(vm.cpus); disk.text = String(vm.disk)
        iso.text = vm.iso
        user.text = vm.user || ""
        clip.on = vm.clip !== false
        problem = ""
        mem.input.forceActiveFocus(); mem.input.selectAll()
    }
    onVisibleChanged: if (visible) load()

    function whenStopped(what) {
        if (!stopped) problem = "Shut " + vm.name + " down first to " + what
        return stopped
    }

    function save() {
        const u = user.text.trim()
        if (u !== "" && !/^[a-z_][a-z0-9_-]{0,31}$/.test(u)) { problem = "User: lower-case letters, digits, - and _"; return }
        if (u !== (vm.user || "")) ctl.run(["set", vm.name, "user", u])
        if (clip.on !== (vm.clip !== false)) ctl.run(["set", vm.name, "clip", clip.on ? "on" : "off"])
        if (!stopped) { done(); return }
        const whole = t => /^[0-9]+$/.test(t.trim())
        if (!whole(mem.text) || !whole(cpus.text) || !whole(disk.text)) { problem = "Memory, CPUs and disk are whole numbers"; return }
        if (+disk.text < vm.disk) { problem = "The disk can't be made smaller: " + vm.disk + " GB or more"; return }
        // Only the bottoms, as the steppers' from and to are for counting: the memory's top is the host's (garage-ctl
        // says it), and a disk whose size can't be read (0) mustn't stop the other changes
        if (+mem.text < 1) { problem = "Memory: at least 1 GB"; return }
        if (!cpus.ok) { problem = "CPUs: 1 to " + cpus.to; return }
        const name = vm.name, changes = []
        if (+mem.text !== vm.mem / 1024) changes.push(["mem", mem.text.trim()])
        if (+cpus.text !== vm.cpus) changes.push(["cpus", cpus.text.trim()])
        if (+disk.text !== vm.disk) changes.push(["disk", disk.text.trim()])
        if (iso.text.trim() !== vm.iso) changes.push(["iso", iso.text.trim()])
        for (const ch of changes) ctl.run(["set", name].concat(ch))
        done()
    }

    IsoPicker { id: picker }

    Text {
        text: root.vm ? root.vm.name : ""
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
    }

    Row {
        id: sizes
        spacing: 16
        readonly property real fieldWidth: Math.min(130, (parent.width - 2 * spacing) / 3)
        // Read-only while it runs: − + and ↑ ↓ refuse then, as typing does. The disk counts down only to its size now
        AppStepper { id: mem; c: root.c; width: sizes.fieldWidth; label: "Memory"; hint: "GB"; from: 1; to: 1024; input.readOnly: !root.stopped; onRefused: root.whenStopped("change these"); onAccepted: root.save(); onEscaped: root.done() }
        AppStepper { id: cpus; c: root.c; width: sizes.fieldWidth; label: "CPUs"; hint: "1 to 8"; from: 1; to: 8; input.readOnly: !root.stopped; onRefused: root.whenStopped("change these"); onAccepted: root.save(); onEscaped: root.done() }
        AppStepper { id: disk; c: root.c; width: sizes.fieldWidth; label: "Disk"; hint: "GB"; from: root.vm ? Math.max(1, root.vm.disk) : 1; to: 65536; input.readOnly: !root.stopped; onRefused: root.whenStopped("change these"); onAccepted: root.save(); onEscaped: root.done() }
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "The disk can be made larger, not smaller." + (root.vm && root.vm.used !== undefined ? " " + root.vm.used + " GB is in use." : "")
            + " Newer Linux systems use the new space after a restart; in others, extend the partition yourself."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption; lineHeight: 1.3
    }

    // The ISO: a path, chosen in a dialog or typed, and out with Eject. It boots after the disk, so an installed VM
    // boots its disk with one in.
    Row {
        width: parent.width
        spacing: 8
        AppField {
            id: iso
            c: root.c
            width: parent.width - choose.width - 8 - (eject.visible ? eject.width + 8 : 0)
            label: "Install disc (ISO)"; hint: root.narrow ? "for a disk with no system" : "Used when the disk has no system yet"
            input.readOnly: !root.stopped
            onRefused: root.whenStopped("change the ISO")
            onAccepted: root.save(); onEscaped: root.done()
        }
        AppButton {
            id: choose
            anchors.bottom: parent.bottom; anchors.bottomMargin: 2
            c: root.c; glyph: "folder-open"; label: root.narrow ? "" : "Choose…"; tip: root.narrow ? "Choose an ISO" : ""
            onClicked: if (root.whenStopped("change the ISO")) picker.pick(iso.text, p => iso.text = p)
        }
        AppButton {
            id: eject
            anchors.bottom: parent.bottom; anchors.bottomMargin: 2
            c: root.c; glyph: "eject"; label: root.narrow ? "" : "Eject"; tip: root.narrow ? "Eject the ISO" : ""
            visible: iso.text !== ""
            onClicked: if (root.whenStopped("eject the ISO")) iso.text = ""
        }
    }

    // Who `ssh NAME` logs in as: an image's VM has its first boot's, an installed one the user typed in its installer
    AppField {
        id: user
        c: root.c
        width: Math.min(200, parent.width)
        label: "SSH user"; hint: "The user name for ssh " + (root.vm ? root.vm.name : "NAME")
        onAccepted: root.save(); onEscaped: root.done()
    }

    // The host's clipboard into it as its window gets the keyboard (#3117: overlay/ClipSync.qml; p sends it either way),
    // and its own onto the host's as the window loses it (#3442)
    AppCheck {
        id: clip
        c: root.c
        label: "Share the clipboard with this machine"
        onAccepted: root.save()
    }

    AppNote {
        visible: root.problem !== ""
        width: parent.width
        c: root.c
        closable: false
        text: root.problem
    }

    // Save and Cancel on the left, deleting the machine on the right
    Item {
        width: parent.width
        height: answers.height
        Row {
            id: answers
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
        // Its glyph and cap alone where the label wouldn't leave room beside the answers (the card in a 720 window):
        // compact, not an empty label, as fullWidth counts the label either way and so doesn't loop back
        AppButton {
            id: del
            readonly property bool tight: root.narrow || answers.width + fullWidth + 16 > parent.width
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            c: root.c; large: true; quiet: true; glyph: "trash-2"; label: "Delete machine…"; compact: tight; cap: "⌘⌫"
            tip: tight ? "Delete machine" : ""
            onClicked: if (root.whenStopped("delete it")) root.deleteVm()
        }
    }
}
