import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// This computer's name, as phones and other computers see it in LocalSend, AirPlay and Ferry: the pretty host name, or the
// host name as they show it without one
Scope {
    id: p
    property string name: ""                // "" = not read yet
    readonly property bool busy: writer.busy        // systemd-hostnamed's polkit may be asking for the password
    property string error: ""               // why the last one failed
    signal renamed(string name)
    signal failed(string why)
    function read() { reader.reread() }
    function set(v) {
        error = ""
        // AirPlay Receiver reads the name when it starts; LocalSend and Ferry on every use
        writer.run(Lasting.command(["bash", "-c",
            'hostnamectl set-hostname --pretty "$1" || exit; systemctl --user try-restart nightdrive-airplay.service; exit 0', "_", v]), v)
    }
    Sh {
        id: reader
        script: 'n=$(hostnamectl --pretty 2>/dev/null); [ -n "$n" ] || { n=$(uname -n); n=${n%%.*}; n=${n^}; }; echo "$n"'
        onResult: text => p.name = text.trim()
    }
    ShQueue {
        id: writer
        onDone: (v, text, code) => {
            if (code === 0) { p.name = v; p.renamed(v) }
            else { p.error = text.trim() || "Renaming failed"; p.failed(p.error) }
            p.read()
        }
    }
}
