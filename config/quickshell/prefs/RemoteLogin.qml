import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Remote login: SSH into this computer, off by default like a Mac's (Fedora's preset leaves sshd off). When on, the
// firewall lets it in over Tailscale and on the networks trusted (hypr/scripts/remote-login), not on a café's
Scope {
    id: p
    property string state: ""               // on | off | none (no openssh-server), "" = not read yet
    property var net: ({})                  // the network the traffic goes out on: { uuid, name, allowed: yes | no | "" },
                                            // empty off Wi-Fi and cable or without firewalld
    property bool open: false               // no firewalld: SSH isn't kept to the networks trusted
    // From the change until the state is read again (the password prompt open meanwhile), its switches wait in place:
    // setting the new state at once showed it on before the password, and back off a while after a cancel
    property bool busy: false
    property bool written: false            // … and only the reading after it ends that
    property string error: ""               // why the last change failed; a cancelled password isn't said
    signal failed(string why)
    readonly property bool there: state === "on" || state === "off"

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/remote-login"
    function read() { reader.reread() }
    function set(on) { change([on ? "on" : "off"]) }
    function allow(yes) { change([yes ? "allow" : "deny", net.uuid]) }
    function change(args) {
        if (busy) return
        error = ""
        busy = true
        writer.run(Lasting.command([script].concat(args)))
    }
    Sh {
        id: reader
        command: [p.script, "status"]
        onResult: text => {
            const f = text.replace(/\n$/, "").split("\n")
            p.state = f[0] || ""
            p.net = f[1] ? { uuid: f[1], name: f[2] || "", allowed: f[3] || "" } : {}
            p.open = f[4] === "open"
            if (p.written) { p.written = false; p.busy = false }
        }
    }
    // firewalld's and systemd's polkit ask for the password; cancelling either leaves the switch as it was
    // (remote-login says "Not authorized" for firewall-cmd, systemctl "Access denied")
    ShQueue {
        id: writer
        onDone: (job, text, code) => {
            if (code !== 0 && !/not authorized|authorization failed|access denied|cancel/i.test(text)) {
                p.error = text.trim() || "It didn't change"
                p.failed(p.error)
            }
            p.written = true
            p.read()
        }
    }
}
