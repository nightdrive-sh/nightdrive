.pragma library
// The keys every Nightdrive app shares (#4245), as vim and ranger have them (#4097): one learnt in one app works in the
// next. The apps' key sheets (? , kit/KeySheet.qml) take their shared rows from here, so a sheet can't drift from the
// list, and sharedkeys_test.py fails when an app's sheet gives a shared key to something else without an exception
// below. The sheets are the apps' keys as data (KeyHelp: "shell.qml does what they say"); each app's
// appkeys_test.py presses the keys (#5667).
//
//   import "kit/SharedKeys.js" as Shared                 (beside the app's kit link)
//   Shared.line("new", "New note")   → ["n  ⌘N", "New note"]: the shared keys, the app's own words
//   Shared.group("Window", ["help", "quit"])            → { title: "Window", keys: [["?", "These keys"], ["⌘Q", "Quit"]] }
//   Shared.like("back", "← ⌫  h", "Up a folder")        → ["← ⌫  h", "Up a folder"]: some of back's keys, and keys of
//                                                         the app's own (⌫), where not all of them work or more do
//
// A wording never changes the key: an app that needs another key for a shared meaning, or a shared key for another
// meaning, says so in exceptions, with why. places: the places of the app's appkeys_test.py it holds in ([]: none of them, only
// a form's field, say); without it the key isn't held to its meaning anywhere in the app. The body between the markers is plain JSON, so the test reads it without
// Quickshell: keep it JSON (quoted names, no comments, no trailing commas). `keys` is KeyCap's format: alternatives two
// spaces apart, Shift written (⇧G).

const DATA = (
// shared-keys-json-begin
{
  "keys": [
    { "id": "move",      "keys": "↑ ↓  j k",          "what": "Previous, next",                "group": "Moving" },
    { "id": "ends",      "keys": "gg  ⇧G  Home  End", "what": "First, last",                   "group": "Moving" },
    { "id": "jump",      "keys": "⌥ A–Z",             "what": "The next name starting with the letter (more letters at once: a longer start)", "group": "Moving" },
    { "id": "open",      "keys": "l  o  ⏎",           "what": "Open",                          "group": "Moving" },
    { "id": "back",      "keys": "h  ←",              "what": "Back: from the list to the sidebar", "group": "Moving" },
    { "id": "panes",     "keys": "Tab  ⇧Tab",         "what": "Between the sidebar and the list or page", "group": "Moving" },
    { "id": "views",     "keys": "1–9",               "what": "The sidebar's rows, by their place", "group": "Moving" },
    { "id": "stepView",  "keys": "Ctrl ↑ ↓",          "what": "The sidebar's row before, after", "group": "Moving" },
    { "id": "search",    "keys": "/  ⌘F",             "what": "Search",                        "group": "Moving" },
    { "id": "goto",      "keys": "⌘K",                "what": "Go to: a few letters of a name, ⏎", "group": "Moving" },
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
    { "id": "claude",    "keys": "⌘J",                "what": "Show or hide the app's Claude, its field ready to type in", "group": "Window" },
    { "id": "sidebar",   "keys": "⌘B",                "what": "Show or hide the sidebar",      "group": "Window" },
    { "id": "reload",    "keys": "⌘R",                "what": "Read it again",                 "group": "Window" },
    { "id": "settings",  "keys": "⌘,",                "what": "Settings",                      "group": "Window" },
    { "id": "help",      "keys": "?",                 "what": "These keys",                    "group": "Window" },
    { "id": "quit",      "keys": "⌘Q",                "what": "Quit",                          "group": "Window" }
  ],
  "exceptions": [
    { "app": "files", "key": "Tab", "places": [], "what": "In the search's field: this folder, names in home, their text", "why": "the keyboard is in the field, whose scope Tab turns" },
    { "app": "files", "key": "⇧Tab", "places": [], "what": "In Claude's field: to its proposals", "why": "the keyboard is in the field then" },
    { "app": "mail", "key": "Tab", "places": [], "what": "In the search's field: this folder only, or all", "why": "the keyboard is in the field, whose scope Tab turns" },
    { "app": "mail", "key": "⇧Tab", "places": [], "what": "In Claude's field: to its newest card", "why": "the keyboard is in the field then" },
    { "app": "calendar", "key": "Tab", "places": [], "what": "In an event's form: the next field", "why": "the keyboard is in the field then" },
    { "app": "calendar", "key": "⇧Tab", "places": [], "what": "In Claude's field: to its proposals", "why": "the keyboard is in the field then" },
    { "app": "contacts", "key": "Tab", "places": [], "what": "While editing: the next field", "why": "the keyboard is in the field then" },
    { "app": "forge", "key": "Tab", "places": [], "what": "In Settings: the next field", "why": "the keyboard is in the field then" },
    { "app": "forge", "key": "⇧Tab", "places": [], "what": "In Claude's field: to the card of what it proposes", "why": "the keyboard is in the field then" },
    { "app": "notes", "key": "Tab", "places": [], "what": "While writing: nest a list item", "why": "the keyboard is in the text then" },
    { "app": "notes", "key": "⇧Tab", "places": [], "what": "While writing: lift a list item out", "why": "the keyboard is in the text then" },
    { "app": "notes", "key": "⌘B", "places": [], "what": "While writing: bold", "why": "as in every editor; elsewhere it is the sidebar's" },
    { "app": "story", "key": "Tab", "places": [], "what": "While writing: nest a list item", "why": "the keyboard is in the text then; Esc goes back to the tree" },
    { "app": "story", "key": "⇧Tab", "places": [], "what": "While writing: lift a list item out", "why": "the keyboard is in the text then; Esc goes back to the tree" },
    { "app": "story", "key": "⌘B", "places": [], "what": "While writing: bold", "why": "as in every editor; elsewhere it is the tree's" },
    { "app": "notes", "key": "⌘K", "places": [], "what": "While writing: a link", "why": "as in every editor; the keyboard is in the text then" },
    { "app": "story", "key": "⌘K", "places": [], "what": "While writing: a link", "why": "as in every editor; the keyboard is in the text then" },
    { "app": "recorder", "key": "Tab", "places": [], "what": "While recording: the recordings, or back to the strip", "why": "there is no sidebar: these are its only two panes" },
    { "app": "recorder", "key": "⇧Tab", "places": [], "what": "While recording: the recordings, or back to the strip", "why": "there is no sidebar: these are its only two panes" },
    { "app": "files", "key": "h", "places": ["grid"], "what": "In the grid: the one at the left", "why": "the grid moves in two directions: hjkl, as Today's; Esc goes back" },
    { "app": "files", "key": "l", "places": ["grid"], "what": "In the grid: the one at the right", "why": "the grid moves in two directions: hjkl, as Today's; ⏎ and o open" },
    { "app": "photos", "key": "h", "places": ["grid", "narrow grid", "photo", "narrow photo"], "what": "The photo before", "why": "the timeline is a grid: hjkl, as in Files'; from its first photo h goes to the sidebar" },
    { "app": "photos", "key": "←", "places": ["grid", "narrow grid", "photo", "narrow photo"], "what": "The photo before (→ the next)", "why": "photos are turned with ← →, on the timeline and one open" },
    { "app": "photos", "key": "l", "places": ["grid", "narrow grid", "photo", "narrow photo"], "what": "The next photo", "why": "the timeline is a grid: hjkl, as in Files'; ⏎ and o open" },
    { "app": "photos", "key": "⏎", "places": ["photo", "narrow photo"], "what": "With a photo open: back to the timeline", "why": "nothing is left to open, and the key that opened it closes it, as Space does" },
    { "app": "podcasts", "key": "p", "what": "Play the episode", "why": "a player: nothing is cut or copied here, so paste has no use, as in Deck" },
    { "app": "podcasts", "key": "n", "what": "Now playing, and back", "why": "nothing new is made here, and n goes to what plays in Deck too" },
    { "app": "podcasts", "key": "←", "what": "Back 15 s (→ on 30 s)", "why": "the arrows seek in a sound, as in Files' preview and Recorder; h goes back" },
    { "app": "disk-usage", "key": "o", "places": ["list", "folder"], "what": "Show it in Files", "why": "l ⏎ go into a folder here; o opens it where files are handled" },
    { "app": "recorder", "key": "o", "what": "Show the recording's file in Files", "why": "a recording opens with ⏎ and l; o shows its file" },
    { "app": "garage", "key": "c", "places": ["snapshots"], "what": "In the snapshots: duplicate one, after asking its name", "why": "the copy goes in the same disk at once: there is nowhere else to paste it" },
    { "app": "studio", "key": "1–9", "places": ["song"], "what": "1 to 4: the roll's grid", "why": "the grid is changed all the time while drawing; ↑ ↓ go among the tracks" },
    { "app": "studio", "key": "Tab", "places": ["songs"], "what": "In Songs: to its Hub switch, and back", "why": "a panel's own controls, as in any dialog" },
    { "app": "studio", "key": "⇧Tab", "places": ["songs"], "what": "In Songs: to its Hub switch, and back", "why": "a panel's own controls, as in any dialog" },
    { "app": "mail", "key": "↑", "places": ["narrow message"], "what": "With the message alone on show: scroll it up", "why": "j k go on to the next message there, as in Mac Mail" },
    { "app": "mail", "key": "↓", "places": ["narrow message"], "what": "With the message alone on show: scroll it down", "why": "j k go on to the next message there, as in Mac Mail" },
    { "app": "contacts", "key": "↑", "places": ["narrow card"], "what": "With the card alone on show: scroll it up", "why": "j k go on to the next contact there, as Mail's" },
    { "app": "contacts", "key": "↓", "places": ["narrow card"], "what": "With the card alone on show: scroll it down", "why": "j k go on to the next contact there, as Mail's" },
    { "app": "tasks", "key": "⇧Tab", "places": ["page"], "what": "On a task's page: its note or Claude, the keys into it", "why": "a page has two sides to write in; Tab goes to the sidebar" },
    { "app": "story", "key": "h", "what": "In the tree: fold the group, or go to its group", "why": "the tree is the sidebar itself: nothing to go back to" },
    { "app": "story", "key": "←", "what": "In the tree: fold the group, or go to its group (→ unfolds)", "why": "the tree is the sidebar itself, and ← → fold as in every tree" },
    { "app": "viewer", "key": "Tab", "what": "Nothing", "why": "its sidebar is for the mouse: the page keeps the keys" },
    { "app": "viewer", "key": "⇧Tab", "what": "Nothing", "why": "its sidebar is for the mouse: the page keeps the keys" },
    { "app": "mail",     "key": "r",  "what": "Reply to all",            "why": "as in every mail app; rename is F2 there" },
    { "app": "mail",     "key": "⌥A–Z", "what": "⌥F in a search: only this folder, or all", "why": "a list of messages has no names in order to jump among" },
    { "app": "files",    "key": "⌘N", "what": "A new window",            "why": "as in every file manager; n and a make a file" },
    { "app": "files",    "key": "p",  "what": "In the big preview: play", "why": "nothing is pasted into a preview" },
    { "app": "files",    "key": "←",  "places": ["preview", "grid"], "what": "In the big preview: a sound 5 s back (→ on); in the grid, the one at the left", "why": "a player's keys there, where nothing goes back; the grid moves in two directions" },
    { "app": "notes",    "key": "⏎",  "what": "While writing: a new line, a list's next item", "why": "the keyboard is in the text then" },
    { "app": "ask-claude", "key": "⏎", "what": "Send; on Claude's card in the conversation: Allow", "why": "the window is a chat: the keyboard is in its field" },
    { "app": "ask-claude", "key": "Esc", "what": "On Claude's card in the conversation: Deny", "why": "the card's own keys, as on its full card" },
    { "app": "deck",     "key": "p",  "what": "Play the album, song or radio", "why": "a player has nothing to paste" },
    { "app": "deck",     "key": "n",  "what": "What plays: its album or radio", "why": "a player makes nothing new (Now playing)" },
    { "app": "deck",     "key": "r",  "what": "Pick for me: an album",   "why": "a player renames nothing (Random)" },
    { "app": "deck",     "key": "←",  "what": "The previous track (→ the next)", "why": "a player's keys, where h and Esc go back" },
    { "app": "deck",     "key": "o",  "what": "Where the sound plays",   "why": "a player has no file to open: o for output" },
    { "app": "recorder", "key": "p",  "what": "Play or pause",           "why": "nothing is pasted among recordings" },
    { "app": "recorder", "key": "←",  "what": "A recording 5 s back (→ on)", "why": "a player's keys, where nothing goes back" },
    { "app": "recorder", "key": "⏎",  "what": "While recording: save it", "why": "the strip is all there is then: nothing to open" },
    { "app": "inbox",    "key": "p",  "what": "Play or pause its sound", "why": "nothing is pasted among messages" },
    { "app": "inbox",    "key": "←",  "what": "With a message's sounds: the one before (→ after)", "why": "to compare a few quickly; h still goes back" },
    { "app": "tasks",    "key": "⏎",  "what": "On a task's page: Do task, Continue or Stop", "why": "the page is open already: ⏎ is its strong button" },
    { "app": "calendar", "key": "h",  "what": "Previous day in the grid", "why": "the grid moves in two directions: hjkl" },
    { "app": "calendar", "key": "l",  "what": "Next day in the grid",    "why": "the grid moves in two directions: hjkl" },
    { "app": "calendar", "key": "←",  "what": "Previous day in the grid; in an event's question or a form, the choice before", "why": "the grid moves in two directions, as h; a question's buttons and a form's calendar sideways" },
    { "app": "calendar", "key": "j",  "what": "On an event: join its meeting", "why": "an event is one card, with nothing to move through; Join is what it is opened for" },
    { "app": "calendar", "key": "⏎",  "what": "On an event: close it; in a new or edited one: save it", "why": "the card is open already: ⏎ is its strong button" },
    { "app": "calendar", "key": "↓",  "what": "In a form's date: a month to pick from", "why": "a form's field opens its list downwards, as anywhere" },
    { "app": "today",    "key": "r",  "what": "Claude suggests again",   "why": "a review of the day renames nothing" },
    { "app": "forge",    "key": "s",  "what": "With the model full screen: fly back", "why": "w a s d fly, as in every 3D game; nothing is marked there" },
    { "app": "forge",    "key": "d",  "what": "With the model full screen: fly right", "why": "w a s d fly, as in every 3D game; nothing is trashed there" },
    { "app": "forge",    "key": "←",  "what": "With the model full screen: turn it (→ the other way)", "why": "a 3D view has no list to go back from; Esc goes back" },
    { "app": "tasks",    "key": "r",  "what": "Run a quick task's command", "why": "only in Quick tasks, whose rows have no name to rename (#4489)" },
    { "app": "today",    "key": "h",  "what": "In Overview: the card at the left (from the left ones, the sidebar)", "why": "the cards are a grid: hjkl, as Calendar's" },
    { "app": "today",    "key": "l",  "what": "In Overview: the card at the right", "why": "the cards are a grid: hjkl, as Calendar's; ⏎ and o open" },
    { "app": "today",    "key": "←",  "what": "In Overview: the card at the left (→ the right)", "why": "the cards are a grid: two directions, as Calendar's" },
    { "app": "garage",   "key": "s",  "what": "Start or stop",           "why": "nothing is selected there" },
    { "app": "garage",   "key": "⏎",  "what": "In the snapshots: restore one", "why": "a snapshot has nothing to open: restoring is what it is for" },
    { "app": "forge",    "key": "p",  "what": "Print again, with the same settings", "why": "p is for print there; what x cut is pasted with v" },
    { "app": "forge",    "key": "⏎",  "what": "On a print's page: print it", "why": "the page is open already: ⏎ is its strong button" },
    { "app": "forge",    "key": "n",  "what": "Before it prints, when it offers to start later: print now", "why": "a question is up, where nothing new is made: n for now" },
    { "app": "forge",    "key": "↑",  "what": "In a template's number: a step up; with the model full screen: tilt it", "why": "the keyboard is in the field then, Tab goes to the next; a 3D view has no list to move in" },
    { "app": "forge",    "key": "↓",  "what": "In a template's number: a step down; with the model full screen: tilt it the other way", "why": "the keyboard is in the field then, Tab goes to the next; a 3D view has no list to move in" },
    { "app": "story",    "key": "s",  "what": "The story's menu",        "why": "nothing is selected there" },
    { "app": "story",    "key": "c",  "what": "To Claude's field",       "why": "the tree copies nothing; ⌘C is the text's while writing" },
    { "app": "story",    "key": "Esc", "what": "In the tree: write in the file", "why": "Esc goes between the tree and the text, both ways" },
    { "app": "story",    "key": "⏎",  "what": "While writing: a list's next item; in Claude's field: send", "why": "the keyboard is in the text then" },
    { "app": "controllers", "key": "h", "what": "On the drawing: the control at the left (from the left edge, the devices)", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "←", "what": "On the drawing: the control at the left (→ the right)", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "l", "what": "On the drawing: the control at the right", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "↑", "what": "On the drawing: the control above", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "↓", "what": "On the drawing: the control below", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "j", "what": "On the drawing: the control below", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "k", "what": "On the drawing: the control above", "why": "the controls are where they are on the device: hjkl go over it, as Home's cards" },
    { "app": "controllers", "key": "⇧↑", "what": "On the drawing: as ↑", "why": "nothing is marked on it" },
    { "app": "controllers", "key": "⇧↓", "what": "On the drawing: as ↓", "why": "nothing is marked on it" },
    { "app": "home",     "key": "⏎",  "what": "On a page: turn on or off, run, lock", "why": "a light or a button has nothing to open: switching is what it is for" },
    { "app": "home",     "key": "←",  "what": "In rows: dim, a step down (→ up); among cards: the card at the left", "why": "a value's slider goes sideways, and cards are a grid, as Today's; h and Esc go back" },
    { "app": "home",     "key": "h",  "what": "Among cards: the card at the left (from the left ones, the sidebar)", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "home",     "key": "l",  "what": "Among cards: the card at the right", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "home",     "key": "↑",  "what": "Among cards: the card above", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "home",     "key": "↓",  "what": "Among cards: the card below", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "home",     "key": "j",  "what": "Among cards: the card below", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "home",     "key": "k",  "what": "Among cards: the card above", "why": "the cards are a grid: hjkl, as Today's" },
    { "app": "settings", "key": "←", "places": ["slider", "grid", "displays", "access", "instructions"], "what": "On a slider: a step down (→ up); in a row's own page, back to the page; in Background, the picture at the left (from the first column, back to the page); in Arrange displays, moves the screen left; in Access, the column before", "why": "a slider, pictures, screens and a grid of areas go sideways; h and Esc go back" },
    { "app": "settings", "key": "h", "places": ["grid", "displays", "access", "instructions"], "what": "In a row's own page: back to the page; in Background and Access: the one at the left (from the first column, back to the page); in Arrange displays, back to the page", "why": "the pictures and the areas are a grid: hjkl, as Files'; a view in the page's place goes back to the page first" },
    { "app": "settings", "key": "l", "places": ["grid", "access"], "what": "In Background and Access: the one at the right", "why": "the pictures and the areas are a grid: hjkl, as Files'; ⏎ and o open" },
    { "app": "settings", "key": "j", "places": ["grid"], "what": "In Background: the picture below", "why": "the pictures are a grid: hjkl, as Files'" },
    { "app": "settings", "key": "k", "places": ["grid"], "what": "In Background: the picture above", "why": "the pictures are a grid: hjkl, as Files'" },
    { "app": "settings", "key": "↓", "places": ["grid", "displays"], "what": "In Background: the picture below; in Arrange displays, moves the screen down", "why": "both go in two directions, as with ←" },
    { "app": "settings", "key": "↑", "places": ["grid", "displays"], "what": "In Background: the picture above; in Arrange displays, moves the screen up", "why": "both go in two directions, as with ←" },
    { "app": "settings", "key": "⇧↓", "places": ["grid", "displays"], "what": "In Background and Arrange displays: as ↓", "why": "nothing is marked there" },
    { "app": "settings", "key": "⇧↑", "places": ["grid", "displays"], "what": "In Background and Arrange displays: as ↑", "why": "nothing is marked there" },
    { "app": "settings", "key": "Tab", "places": ["displays"], "what": "In Arrange displays: the next screen", "why": "the arrows move the picked screen, so another is picked with Tab; Esc and h go back" },
    { "app": "settings", "key": "⇧Tab", "places": ["displays"], "what": "In Arrange displays: the screen before", "why": "the arrows move the picked screen, so another is picked with Tab; Esc and h go back" },
    { "app": "settings", "key": "1–9", "places": ["access"], "what": "In Access: 1 to 3 are Allow, Ask or No", "why": "a right has three choices, numbered so in its menu" },
    { "app": "studio", "key": "r",  "what": "Record the MIDI keyboard into the track", "why": "a DAW's record key; a track is renamed by a click on its name" },
    { "app": "studio", "key": "l",  "what": "Take the loop away",      "why": "a roll has nothing to open: l for loop" },
    { "app": "studio", "key": "x",  "what": "The Mixer page, or back",  "why": "x for mixer; notes are cut with ⌘X, and only selected ones" },
    { "app": "studio", "key": "c",  "what": "Metronome on or off",     "why": "a DAW's click; notes are copied with ⌘C, and only selected ones" },
    { "app": "studio", "key": "s",  "what": "Solo the track (m mutes)", "why": "a mixer's mute and solo; notes are marked with the mouse" },
    { "app": "studio", "key": "d",  "what": "The roll's Draw tool (the pencil)", "why": "a drawing app's pen and arrow pair (v); notes are deleted with Del and ⌫, and only selected ones" },
    { "app": "studio", "key": "v",  "what": "The roll's Select tool (the arrow)", "why": "a drawing app's arrow; notes are pasted with ⌘V" },
    { "app": "studio", "key": "h",  "what": "Hide the track from the faint notes behind the others", "why": "a roll and its track list have nothing to go back from: h for hide" },
    { "app": "studio", "key": "⏎",  "what": "Play from the start, or the loop's start", "why": "a DAW's return to zero (Logic's); a roll has nothing to open" },
    { "app": "studio", "key": "←",  "what": "With notes selected: move them a grid step earlier (→ later); without, the marker", "why": "a roll's notes and playhead move in time, as a DAW's arrows do; nothing goes back" },
    { "app": "studio", "key": "↑",  "what": "With notes selected: move them a step up in the scale", "why": "a DAW's arrows move the selected notes; without a selection ↑ picks a track as before" },
    { "app": "studio", "key": "↓",  "what": "With notes selected: move them a step down in the scale", "why": "a DAW's arrows move the selected notes; without a selection ↓ picks a track as before" },
    { "app": "studio", "key": "⇧↑", "what": "With notes selected: move them an octave up", "why": "a DAW's octave key; notes are selected with the mouse, not on the way" },
    { "app": "studio", "key": "⇧↓", "what": "With notes selected: move them an octave down", "why": "a DAW's octave key; notes are selected with the mouse, not on the way" },
    { "app": "reader",   "key": "←",  "what": "On the front page: the story at the left (from the left edge, the page before, or the sidebar); in an article, turn the page back (→ on); on the shelf, the book before (from the first, the sidebar)", "why": "its pages turn sideways like a magazine's, and the front page is a grid, as Today's; h and Esc go back" },
    { "app": "reader",   "key": "h",  "what": "On the front page: the story at the left (from the left edge, the page before, or the sidebar)", "why": "the front page is a grid: hjkl, as Today's" },
    { "app": "reader",   "key": "l",  "what": "On the front page: the story at the right (from the right edge, the next page)", "why": "the front page is a grid: hjkl, as Today's; ⏎ opens" },
    { "app": "reader",   "key": "s",  "what": "Save the story, or no longer", "why": "nothing is marked among stories: s saves, as in feed readers" },
    { "app": "viewer",   "key": "⏎",  "what": "After a page number: go to that page", "why": "a document has no rows to open; a number and ⏎ go to a page, as in every PDF viewer" },
    { "app": "viewer",   "key": "n",  "what": "The search's next match (⇧N the one before)", "why": "a viewer makes nothing new; n N step through matches, as in vim and less" },
    { "app": "maps",     "key": "←", "places": ["map", "narrow map"], "what": "On the map: move the map left (→ right)", "why": "a map has no rows: its arrows move it, as in every map; h and Tab go to the sidebar" },
    { "app": "maps",     "key": "↑", "places": ["map", "narrow map"], "what": "On the map: move the map up", "why": "a map has no rows: its arrows move it, as in every map; h and Tab go to the sidebar" },
    { "app": "maps",     "key": "↓", "places": ["map", "narrow map"], "what": "On the map: move the map down", "why": "a map has no rows: its arrows move it, as in every map; h and Tab go to the sidebar" },
    { "app": "maps",     "key": "j", "places": ["map", "narrow map"], "what": "On the map: move the map down", "why": "a map has no rows: its arrows move it, as in every map; h and Tab go to the sidebar" },
    { "app": "maps",     "key": "k", "places": ["map", "narrow map"], "what": "On the map: move the map up", "why": "a map has no rows: its arrows move it, as in every map; h and Tab go to the sidebar" },
    { "app": "maps",     "key": "⇧↑", "places": ["map", "narrow map"], "what": "On the map: as ↑", "why": "nothing is marked on a map" },
    { "app": "maps",     "key": "⇧↓", "places": ["map", "narrow map"], "what": "On the map: as ↓", "why": "nothing is marked on a map" }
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

// A row whose keys mean what ids (an id or a list of them) mean, written as the app has them: some of the shared keys
// (where not all of them work there, as Files' n without ⌘N) and keys of its own beside them (Files' ⌫ beside h ←). The
// test holds each shared key in it to ids, so it can't give one to something else. Shared.line where all of them work.
function like(ids, keys, what) {
    for (const id of [].concat(ids)) if (!entry(id)) console.warn("SharedKeys: no key " + id)
    return [keys, what]
}

// The exceptions of one app ("mail")
function exceptionsOf(app) { return exceptions.filter(e => e.app === app) }
