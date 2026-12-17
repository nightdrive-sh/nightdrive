import QtQuick
import qs
import Quickshell
import qs.kit

// A new VM, from a ready-made disk image (images.json: Fedora 44 Minimal) or an ISO. From an image it needs no
// installer: it is ready at its first boot with the user asked for here (garage-ctl create-image), and an image not yet
// downloaded is fetched first, the VM waiting in the sidebar meanwhile (Images.qml). From an ISO it gets an empty
// disk and boots the installer (garage-ctl create); the ISO field starts with the newest .iso in ~/Downloads (garage-ctl isos).
// What is wrong with what was typed shows under the fields, and the panel stays open. Kit parts in today's style, as
// Files' Print panel (#4927, #4972): the source an AppSegments, the sizes AppSteppers (↑ ↓ count them), the problem
// lines AppNotes, the answers AppButtons with their keys as caps.
AppPanel {
    id: root
    required property QtObject ctl
    required property QtObject images
    property string source: "iso"           // an image's id, or "iso"
    property string problem: ""
    property var sshKey: ({})                // garage-ctl ssh-key: the key a VM from an image gets, {} for none
    readonly property var image: source === "iso" ? null : images.image(source)
    readonly property bool fromImage: image !== null
    signal done()
    cardWidth: 560
    // The panel is the window's size: below this the card is narrow (#2030), and the rows below share its width
    // instead of keeping their fixed ones, Choose… becoming its glyph
    readonly property bool narrow: width < 520
    onOutsideTapped: done()

    onVisibleChanged: if (visible) {
        images.refresh()
        name.text = ""; user.text = Quickshell.env("USER") || Quickshell.env("HOME").split("/").pop(); pass.text = ""
        mem.text = "4"; cpus.text = "4"; problem = ""
        pick(images.list.length ? images.list[0].id : "iso")
        ctl.run(["isos"], out => { const l = out.trim().split("\n"); iso.text = l[0] || "" })
        ctl.run(["ssh-key"], out => { try { sshKey = JSON.parse(out) } catch (e) { sshKey = {} } })
        name.input.forceActiveFocus()
    }
    // An image's disk needs only room to grow from its own; an installer wants more
    function pick(id) { source = id; problem = ""; disk.text = id === "iso" ? "40" : "20" }

    function check() {
        const whole = t => /^[0-9]+$/.test(t.trim())
        // garage-ctl's rule (good_name): the name is its folder's
        if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name.text) || name.text === "images")
            return "A name: letters, digits, - . _, starting with a letter or digit"
        if (ctl.vms.some(v => v.name === name.text) || images.waiting.some(v => v.name === name.text))
            return "There is a VM called " + name.text + " already"
        if (fromImage && !/^[a-z_][a-z0-9_-]*$/.test(user.text)) return "A user name: small letters, digits, - _"
        if (fromImage && pass.text === "") return "A password for " + user.text + " (sudo asks for it)"
        if (!fromImage && iso.text.trim() === "") return "An ISO: Choose… one"
        if (!whole(mem.text) || !whole(cpus.text) || !whole(disk.text)) return "Memory, CPUs and disk are whole numbers"
        // Only the bottoms: the memory's top is the host's, which garage-ctl says (sizes)
        if (+mem.text < 1) return "Memory: at least 1 GB"
        if (!cpus.ok) return "CPUs: 1 to " + cpus.to
        if (+disk.text < 1) return "Disk: at least 1 GB"
        if (fromImage && +disk.text < image.minDisk) return "Disk: at least " + image.minDisk + " GB for " + image.name
        return ""
    }
    function create() {
        problem = check()
        if (problem !== "") return
        const vm = { name: name.text, mem: mem.text.trim(), disk: disk.text.trim(), cpus: cpus.text.trim() }
        if (fromImage) images.create(Object.assign(vm, { id: image.id, user: user.text, pass: pass.text }))
        else ctl.run(["create", vm.name, iso.text.trim(), vm.mem, vm.disk, vm.cpus], () => {
            ctl.power("start", vm.name)
            images.made(vm.name)
        })
        done()
    }

    IsoPicker { id: picker }

    Text { text: "New machine"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }

    // Where it comes from: each ready-made image, or an ISO, as one switch. Its parts are the ids in this order, "iso"
    // last; a narrow card shows their glyphs alone, the tip naming them
    AppSegments {
        id: sources
        readonly property var ids: root.images.list.map(i => i.id).concat(["iso"])
        c: root.c
        compact: root.narrow
        options: root.images.list.map(i => ({ label: i.name, glyph: "hard-drive", tip: root.narrow ? i.name : "" }))
            .concat([{ label: "ISO file", glyph: "disc", tip: root.narrow ? "ISO file" : "" }])
        current: Math.max(0, ids.indexOf(root.source))
        onPicked: i => root.pick(ids[i])
    }
    // Only a failed download says anything here: one to come shows in the button (Download and create), one under way in
    // the sidebar
    AppNote {
        visible: root.fromImage && root.image.state === "failed"
        width: parent.width
        c: root.c
        closable: false
        text: visible ? "The last download failed: " + root.image.error : ""
    }

    AppField { id: name; c: root.c; width: parent.width; label: "Name"; hint: "letters, digits, - . _"; onAccepted: root.create(); onEscaped: root.done() }
    Row {
        id: login
        visible: root.fromImage
        spacing: 16
        readonly property real fieldWidth: Math.min(200, (parent.width - spacing) / 2)
        AppField { id: user; c: root.c; width: login.fieldWidth; label: "User"; onAccepted: root.create(); onEscaped: root.done() }
        AppField {
            id: pass; c: root.c; width: login.fieldWidth; label: "Password"
            input.echoMode: TextInput.Password
            onAccepted: root.create(); onEscaped: root.done()
        }
    }
    // Which of the host's ssh keys its first boot puts in the VM (a key file, else the ssh agent's: 1Password's), so
    // the user knows before whether `ssh NAME` will ask for the password
    Text {
        visible: root.fromImage
        width: parent.width
        wrapMode: Text.Wrap
        text: !root.sshKey.type ? "No ssh key found (~/.ssh/id_*.pub or an ssh agent): ssh asks for the password"
            : "ssh: your " + root.sshKey.type + " key" + (root.sshKey.name ? " “" + root.sshKey.name + "”" : "")
              + (root.sshKey.from === "agent" ? " from the ssh agent" : " (" + root.sshKey.from + ")")
              + ", so ssh " + (name.text || "NAME") + " needs no password"
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Row {
        visible: !root.fromImage
        width: parent.width
        spacing: 8
        AppField {
            id: iso; c: root.c; label: "ISO"
            width: parent.width - choose.width - 8
            onAccepted: root.create(); onEscaped: root.done()
        }
        AppButton {
            id: choose
            anchors.bottom: parent.bottom; anchors.bottomMargin: 2
            c: root.c; glyph: "folder-open"; label: root.narrow ? "" : "Choose…"; tip: root.narrow ? "Choose an ISO" : ""
            onClicked: picker.pick(iso.text, p => iso.text = p)
        }
    }
    // The sizes: typed, or counted with − + and ↑ ↓. The memory's top is the host's (garage-ctl says it), so the
    // steppers only keep the numbers whole and above 0; the disk an image's own at least (check)
    Row {
        id: sizes
        spacing: 16
        readonly property real fieldWidth: Math.min(130, (parent.width - 2 * spacing) / 3)
        AppStepper { id: mem; c: root.c; width: sizes.fieldWidth; label: "Memory"; hint: "GB"; from: 1; to: 1024; onAccepted: root.create(); onEscaped: root.done() }
        AppStepper { id: cpus; c: root.c; width: sizes.fieldWidth; label: "CPUs"; hint: "1 to 8"; from: 1; to: 8; onAccepted: root.create(); onEscaped: root.done() }
        AppStepper { id: disk; c: root.c; width: sizes.fieldWidth; label: "Disk"; hint: "GB"; from: 1; to: 65536; onAccepted: root.create(); onEscaped: root.done() }
    }

    AppNote {
        visible: root.problem !== ""
        width: parent.width
        c: root.c
        closable: false
        text: root.problem
    }
    // A Flow, so in a narrow card Cancel goes under Download and create rather than out of it
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: root.fromImage && root.image.state !== "ready" ? "download" : "play"; cap: "Ctrl⏎"
            label: root.fromImage && root.image.state !== "ready" ? "Download and create" : "Create and start"
            onClicked: root.create()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.done()
        }
    }
}
