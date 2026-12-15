import QtQuick
import Quickshell
import Quickshell.Io

// What Deck's config has, the offer to set it up with Claude, and a new Curated list being made. Its own file because
// these hang together (Curated needs the setup, the setup is offered until Curated can work) and apart from the views.
Item {
    id: root
    required property var win

    // Your own Spotify app (likes, search without the shared limits, and Curated, which finds its albums through it),
    // and Curated's taste: what Deck has to go on, a few lines of your own (taste.md), the shelf or what you have played
    // in Deck, as `deck taste` asks (Last.fm went in #5214: its API needs Pro). Until both are there, Deck's setup with
    // Claude is offered for what is missing.
    // The keys are in keys.toml (#3412), its settings in config.toml, where a Deck from before kept the keys too: Deck
    // reads both, and so does this
    readonly property string deckConfig: configText + "\n" + keysText
    readonly property bool hasApp: /^\s*client_id\s*=\s*"[^"]+"/m.test(deckConfig)
    property bool hasNotes: false
    readonly property bool curatedReady: hasApp && (hasNotes || win.lib.shelf.length > 0 || win.lib.history.length > 0)
    readonly property bool configRead: configDone && keysDone
    property string configText: ""
    property bool configDone: false
    MissingFile {
        path: root.win.home + "/.config/deck/config.toml"
        onLoaded: { root.configText = text(); root.configDone = true }
        onLoadFailed: { root.configText = ""; root.configDone = true }
    }
    property string keysText: ""
    property bool keysDone: false
    MissingFile {
        path: root.win.home + "/.config/deck/keys.toml"
        onLoaded: { root.keysText = text(); root.keysDone = true }
        onLoadFailed: { root.keysText = ""; root.keysDone = true }
    }
    MissingFile {
        path: root.win.home + "/.config/deck/taste.md"
        onLoaded: root.hasNotes = text().trim() !== ""
        onLoadFailed: root.hasNotes = false
    }
    // The window's own: whether its first start's offer to set up Deck was put aside
    property var prefs: ({})
    property bool prefsRead: false
    FileView {
        id: prefsFile
        path: root.win.home + "/.config/deck/window.json"
        printErrors: false
        onLoaded: { try { root.prefs = JSON.parse(text()) } catch (e) { root.prefs = {} } root.prefsRead = true }
        onLoadFailed: root.prefsRead = true
    }

    // A new Curated list (`deck curate`: Claude Code, a few minutes, on your Claude plan). It runs on its own, so
    // closing the window doesn't stop it; the list shows up when curated.json changes.
    property bool curating: false
    // Why the last run made no list (the log's last line: "the list was not made (…), the previous list stays"), or "".
    // Curated says it until the next run, as a toast alone would be gone before it is read
    property string lastFailure: ""
    // Only the why from the log's line: Deck's (#5214) is "the list was not made (<why>), the previous list stays";
    // an older Deck's is said whole
    function failure(line) {
        const m = /^=== curate: failed: (.*)$/.exec(line)
        if (!m) return ""
        const why = /^the list was not made \((.*)\), the previous list stays$/.exec(m[1])
        return why ? why[1] : m[1]
    }
    property bool curateAsk: false              // New list asks first (curatePanel)
    readonly property string curateLog: win.home + "/.cache/deck/curate.log"
    function curate() {
        curateAsk = false
        Quickshell.execDetached(["setsid", "-f", win.deckBin, "curate"])
        curating = true
    }
    // Setting up Deck with Claude (`deck-window setup`, which asks only for what is missing): offered at the first start
    // (setupPanel) until it is done or put aside, and by Curated's button until it is done
    property bool setupStarted: false
    readonly property bool setupOffer: configRead && prefsRead && setupStateRead && !curatedReady && !prefs.setupDismissed
                                       && (!setupElsewhere || setupStarted)
    // Started elsewhere (Welcome to Nightdrive, the plugin's page: claude-setup marks it in setup.json), the setup isn't
    // offered again at the first start; Curated's button still offers it until it is done
    property bool setupElsewhere: false
    property bool setupStateRead: false
    FileView {
        path: root.win.home + "/.local/state/nightdrive/setup.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try { root.setupElsewhere = (JSON.parse(text()).tasks || {}).deck === "started" } catch (e) { root.setupElsewhere = false }
            root.setupStateRead = true
        }
        onLoadFailed: root.setupStateRead = true
    }
    // With the Spotify app there, only the taste is missing: that is Deck's own Claude's (#5215), beside the music, which
    // goes on knowing it, not a terminal's one-off session
    function startSetup() {
        if (hasApp) { win.showClaude(true); return }    // says why when there is no Claude (ClaudeChat.turn)
        setupStarted = true
        Quickshell.execDetached([win.home + "/.local/bin/deck-window", "setup"])
    }
    function dismissSetup() {
        prefs = Object.assign({}, prefs, { setupDismissed: true })
        prefsFile.setText(JSON.stringify(prefs) + "\n")
        win.list.forceActiveFocus()
    }
    // Set up while the window is open: Curated, for its New list
    onCuratedReadyChanged: if (curatedReady && setupStarted) win.nav.pickSection("curated")
    Process {
        id: curateCheck
        // A run (this one, or the weekly one) is going; then "done" and the log's last line, for a failure
        command: ["sh", "-c", 'pgrep -f "^[^ ]*deck curate$" >/dev/null && echo run || echo done; tail -n 1 "$1" | cut -c 22-', "sh", root.curateLog]
        stdout: StdioCollector {
            onStreamFinished: {
                const [state, ...rest] = text.split("\n")
                const line = rest.join(" ").trim()
                if (state === "run") { root.curating = true; root.lastFailure = ""; return }
                root.lastFailure = failure(line)
                if (!root.curating) return
                root.curating = false
                if (root.lastFailure) root.win.act.showNote("Curated failed: " + root.lastFailure, true)
                else root.win.act.note = "A new Curated list"
            }
        }
    }
    // Polled only while it matters: a run is going, or Curated is on screen (a weekly run started meanwhile shows there).
    // Not the window's whole life: each check is a sh, pgrep and tail (#4800)
    Timer {
        interval: 2000; repeat: true; triggeredOnStart: true
        running: root.curating || root.win.nav.view.kind === "curated"
        onTriggered: curateCheck.running = true
    }
}
