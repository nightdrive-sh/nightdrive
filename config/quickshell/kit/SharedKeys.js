.pragma library
// The keys every Nightdrive app shares (#4245), as vim and ranger have them (#4097): one learnt in one app works in the
// next. The apps' key sheets (? , kit/KeySheet.qml) take their shared rows from here, so a sheet can't drift from the
// list, and sharedkeys_test.py fails when an app's sheet gives a shared key to something else without an exception
// below. The sheets are the apps' keys as data (KeyHelp: "shell.qml does what they say"); the handlers aren't checked.
//
//   import "kit/SharedKeys.js" as Shared                 (beside the app's kit link)
//   Shared.line("new", "New note")   → ["n  ⌘N", "New note"]: the shared keys, the app's own words
//   Shared.group("Window", ["help", "quit"])            → { title: "Window", keys: [["?", "These keys"], ["⌘Q", "Quit"]] }
//
// A wording never changes the key: an app that needs another key for a shared meaning, or a shared key for another
// meaning, says so in exceptions, with why. The body between the markers is plain JSON, so the test reads it without
// Quickshell: keep it JSON (quoted names, no comments, no trailing commas). `keys` is KeyCap's format: alternatives two
// spaces apart, Shift written (⇧G).

const DATA = (
// shared-keys-json-begin
{
  "keys": [
    { "id": "move",      "keys": "↑ ↓  j k",          "what": "Previous, next",                "group": "Moving" },
    { "id": "ends",      "keys": "gg  ⇧G  Home  End", "what": "First, last",                   "group": "Moving" },
    { "id": "open",      "keys": "l  o  ⏎",           "what": "Open",                          "group": "Moving" },
    { "id": "back",      "keys": "h  ←",              "what": "Back: from the list to the sidebar", "group": "Moving" },
    { "id": "views",     "keys": "1–9",               "what": "The sidebar's rows, by their place", "group": "Moving" },
    { "id": "search",    "keys": "/  ⌘F",             "what": "Search",                        "group": "Moving" },
    { "id": "close",     "keys": "Esc",               "what": "Close, or go back",             "group": "Moving" },
    { "id": "select",    "keys": "s  ⇧↑ ⇧↓  ⌘A",      "what": "Mark, and on to the next; on the way; all (Esc lets go)", "group": "Marking" },
    { "id": "new",       "keys": "n  ⌘N",             "what": "New",                           "group": "Changing" },
    { "id": "newFolder", "keys": "⌘⇧N",               "what": "New folder",                    "group": "Changing" },
    { "id": "rename",    "keys": "r  F2",             "what": "Rename",                        "group": "Changing" },
    { "id": "delete",    "keys": "d  Del  ⌘⌫",        "what": "Delete, or to the trash",       "group": "Changing" },
    { "id": "cut",       "keys": "x  ⌘X",             "what": "Cut",                           "group": "Changing" },
    { "id": "copy",      "keys": "c  ⌘C",             "what": "Copy",                          "group": "Changing" },
    { "id": "paste",     "keys": "v  p  ⌘V",          "what": "Paste, or move what was cut here", "group": "Changing" },
    { "id": "undo",      "keys": "⌘Z",                "what": "Undo",                          "group": "Changing" },
    { "id": "help",      "keys": "?",                 "what": "These keys",                    "group": "Window" },
    { "id": "quit",      "keys": "⌘Q",                "what": "Quit",                          "group": "Window" }
  ],
  "exceptions": [
    { "app": "mail",     "key": "r",  "what": "Reply to all",            "why": "as in every mail app; rename is F2 there" },
    { "app": "files",    "key": "⌘N", "what": "A new window",            "why": "as in every file manager; n and a make a file" },
    { "app": "files",    "key": "p",  "what": "In the big preview: play", "why": "nothing is pasted into a preview" },
    { "app": "deck",     "key": "p",  "what": "Play the album, song or radio", "why": "a player has nothing to paste" },
    { "app": "deck",     "key": "n",  "what": "What plays: its album or radio", "why": "a player makes nothing new (Now playing)" },
    { "app": "deck",     "key": "r",  "what": "Pick for me: an album",   "why": "a player renames nothing (Random)" },
    { "app": "recorder", "key": "p",  "what": "Play or pause",           "why": "nothing is pasted among recordings" },
    { "app": "inbox",    "key": "p",  "what": "Play or pause its sound", "why": "nothing is pasted among messages" },
    { "app": "calendar", "key": "h",  "what": "Previous day in the grid", "why": "the grid moves in two directions: hjkl" },
    { "app": "calendar", "key": "l",  "what": "Next day in the grid",    "why": "the grid moves in two directions: hjkl" },
    { "app": "garage",   "key": "s",  "what": "Start or stop",           "why": "nothing is selected there" },
    { "app": "story",    "key": "s",  "what": "The story's menu",        "why": "nothing is selected there" }
  ]
}
// shared-keys-json-end
)

const keys = DATA.keys
const exceptions = DATA.exceptions

// The entry of id, or null
function entry(id) {
    for (const k of keys) if (k.id === id) return k
    return null
}

// A key sheet's row [keys, what]: the shared keys of id, in the app's own words when it gives them. An unknown id shows
// as itself on the sheet (and fails the test) rather than break the whole sheet.
function line(id, what) {
    const k = entry(id)
    if (!k) { console.warn("SharedKeys: no key " + id); return ["?", id] }
    return [k.keys, what || k.what]
}

// A sheet's group of shared rows: ids are ids, or [id, what] for the app's own words
function group(title, ids) {
    return { title: title, keys: ids.map(i => Array.isArray(i) ? line(i[0], i[1]) : line(i)) }
}

// The exceptions of one app ("mail")
function exceptionsOf(app) { return exceptions.filter(e => e.app === app) }
