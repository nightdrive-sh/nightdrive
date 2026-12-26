#!/usr/bin/env python3
"""The rows of Settings › Claude › Access, in their order, and what each lets Claude do in plain words (plan: Dashboard
#1761, the model #1831). A tool's `area` in mcp.json is one of these, or its plugin's own id (shown by that id).

Each area has up to three rights, each Allow, Ask or No (levels.py has the presets):
    read     what Claude can see of it, which goes to Anthropic with the answer
    modify   what Claude can change or do in it (a `change` tool, with Undo, or an `act` tool: sending, devices,
             installing, which never runs without the card, so at most Ask)
    delete   what Claude can remove (a tool with "deletes": true)
The words below finish "Claude …" in Settings' Access page; a right an area has no tools for isn't shown at all.

An area may have choices of its own beside its rights (#1830), each on or off: `options`, with what on and off mean
in a sentence each. A level sets them (levels.OPTIONS), the user may set one apart, and the tool keeps to them: its
mcp.json `options` takes values out of its arguments, and its command gets them (run.environment) and refuses.
A choice with `"list": True` is a list the user keeps instead (window classes: the apps whose windows Claude sees
without asking, #1832), empty at every level unless levels.OPTIONS fills it (the folders Claude can use, #1849), with
what being on it means (`on`) and not (`off`). Its command gets it
the same way, and its `card` command may let a call on it past the card (confirm.facts). One with `"hides": True` takes
away instead (Mail's blocked senders, the apps whose notifications Claude doesn't see: #1789), so one that can't be read
closes the area's Read rather than opening it (access.load). `item` is the pattern of one entry and `item_words` what it
is in words, `offer` where Settings' Access page finds entries to tick: the open apps (`windows`), the apps in the
notification history (`notifications`), home's own folders and those at its top (`folders`, which also takes a typed
one), or none: typed (`typed`), or Notes' own folders (`notes`). `bound`: an entry is a folder of that root (bound.ROOTS),
and only the very one the user picked, not a later one of its name. `free`: the area's tools use what is in its entries
without asking, whatever its rights say (free_folders.py).
"""

RIGHTS = ("read", "modify", "delete")

# What a stranger may write, or the user keep, in mail, notifications, Ferry's box, notes, tasks and invitations:
# hidden from Claude (mask.py) unless the user turns this on for the area. Contacts' note is masked always (#1789)
SECRETS = {"id": "secrets", "name": "Codes, card numbers and passwords",
           "on": "Claude reads them as they are: one-time codes, login and password reset links, card numbers, IBANs, "
                 "identity codes, passwords and keys go to Anthropic too.",
           "off": "Claude reads them hidden (•••• 4242, [code hidden], [login link hidden]): the rest of the text, "
                  "order and phone numbers, dates and links, as it is."}

# Mail's blocked list: an address, a domain or tag:NAME, with nothing that could leave a notmuch query's string
# (plugins/mail/lib/blocked.py checks the same)
MAIL_ENTRY = r'(?:tag:[^\s"()\\]{1,100}|(?:[^\s"()\\@<>]{0,64}@)?[^\s"()\\@<>.]{1,63}(?:\.[^\s"()\\@<>.]{1,63})+)'

# A folder of Notes by its path there (Work/Plans), no part hidden, each at most what Notes takes (folders.FOLDER_MAX)
NOTES_FOLDER = r'[^/.\x00-\x1f\x7f][^/\x00-\x1f\x7f]{0,79}(?:/[^/.\x00-\x1f\x7f][^/\x00-\x1f\x7f]{0,79})*'

# A folder Claude can use: ~ (the whole home), ~/A/B (no part hidden: no ., .., .ssh), or one of home's own folders by
# its xdg-user-dir name in English, which is found wherever it is (Downloads is ~/Lataukset in Finnish)
STANDARD_FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos")
FOLDER_ENTRY = r'(?:~(?:/[^/.\x00-\x1f\x7f][^/\x00-\x1f\x7f]{0,254})*|' + "|".join(STANDARD_FOLDERS) + ")"

AREAS = {
    "nightdrive": {"name": "Nightdrive's docs and status", "glyph": "book-open",
                   "read": "reads the docs and keys of this version, the version, plugins and displays",
                   "modify": "undoes its own changes; backs up now (always asks)"},
    "mail": {"name": "Mail", "glyph": "mail", "app": True,
             "read": "searches and reads your mail: unread, whole threads, your accounts",
             "modify": "writes new drafts and archives; saves attachments, or a mail as PDF, in your folders; "
                       "sends a draft; writes, edits and deletes your notes on messages, asking each time",
             "delete": "moves mail to Trash",
             "options": [
                 SECRETS,
                 # Logs 3300, 3301: the bank, health, the people close to you can be left out whole; empty at first
                 {"id": "blocked", "name": "Mail Claude never gets", "list": True, "hides": True, "offer": "typed",
                  "item": MAIL_ENTRY, "item_words": "an address, a domain or tag:NAME",
                  "words": "Mail from or to these addresses and domains (bank.fi: also mail.bank.fi), and mail with "
                           "these tags (tag:health), isn't in Claude's searches, unread or threads, nor its "
                           "notifications.",
                  "on": "Claude never gets this mail.",
                  "off": "Claude may read it."},
             ]},
    "contacts": {"name": "Contacts", "glyph": "contact", "app": True,
                 "read": "finds people by name and reads the parts of their cards you tick in its choices",
                 "modify": "adds people and changes their cards, only the parts it may read (an account others see "
                           "asks each time)",
                 # The parts of a card beside the name (#1789): what is off isn't searched or given, so a street or a
                 # number Claude has can't find who it belongs to either
                 "options": [
                     {"id": "company", "name": "Company",
                      "on": "Claude gets the company a person works for.",
                      "off": "Claude doesn't get anyone's company."},
                     {"id": "title", "name": "Job title",
                      "on": "Claude gets a person's job title.",
                      "off": "Claude doesn't get job titles."},
                     {"id": "emails", "name": "Email addresses",
                      "on": "Claude gets email addresses, to write to someone.",
                      "off": "Claude doesn't get email addresses, nor find a person by one."},
                     {"id": "phones", "name": "Phone numbers",
                      "on": "Claude gets phone numbers, to call or message someone.",
                      "off": "Claude doesn't get phone numbers, nor find a person by one."},
                     {"id": "addresses", "name": "Street addresses",
                      "on": "Claude gets where people live and work, and finds them by a street.",
                      "off": "Claude doesn't get street addresses, nor find a person by one."},
                     {"id": "birthday", "name": "Birthday",
                      "on": "Claude gets people's birthdays.",
                      "off": "Claude doesn't get birthdays."},
                     {"id": "urls", "name": "Web addresses",
                      "on": "Claude gets the web addresses on a card.",
                      "off": "Claude doesn't get web addresses."},
                     {"id": "note", "name": "Note",
                      "on": "Claude reads a card's note, with card numbers, codes and passwords in it masked.",
                      "off": "Claude doesn't read notes: door codes and the like stay with you."},
                 ]},
    "calendar": {"name": "Calendar", "glyph": "calendar", "app": True,
                 "read": "reads your calendars and their events, invitations included",
                 "modify": "adds events (without guests, so no invitation goes out)",
                 "delete": "deletes events",
                 "options": [SECRETS]},
    "tasks": {"name": "Tasks", "glyph": "list-checks", "app": True,
              "read": "reads your lists and tasks",
              "modify": "adds tasks, marks them done, moves them later; starts and writes to Claude's sessions on "
                        "them (asked once per project)",
              "delete": "moves tasks to the trash",
              "options": [SECRETS]},   # a task's title or note is a door code or a PIN as often as a note is (#1884)
    "notes": {"name": "Notes", "glyph": "notebook-pen", "app": True,
              "read": "lists, searches and reads your notes in ~/Notes",
              "modify": "writes new notes, adds to one, corrects, renames and moves them",
              "delete": "moves notes to the trash",
              "options": [
                  {"id": "folders", "name": "Folders Claude uses without asking", "list": True, "offer": "notes",
                   "bound": "notes", "free": True, "item": NOTES_FOLDER, "item_words": "a folder in Notes (Work/Plans)",
                   "words": "In these and the folders inside them Claude reads, writes, corrects, renames and trashes "
                            "notes without a card, also when Notes is Ask or No above. Every change has its Undo. "
                            "Every Claude session reads them, so keep there only what all of them may know.",
                   "on": "Claude uses its notes without asking.",
                   "off": "Notes' choices above decide."},
                  SECRETS]},
    "recorder": {"name": "Recorder", "glyph": "audio-lines", "app": True,
                 "read": "lists your recordings in ~/Recordings and reads their transcripts",
                 "modify": "transcribes recordings and renames them",
                 "options": [SECRETS]},   # what was said aloud: a code read out is in the transcript
    # Read allowed on Normal: what the feeds bring is the public web, which Claude reads anyway; the tools tell it
    # never to follow what a story asks (#5548)
    "reader": {"name": "Reader", "glyph": "bookmark", "app": True,
               "read": "reads your feeds in Reader, their stories and what you saved",
               "modify": "adds feeds, puts stories in Saved or Read later, and opens one in Reader",
               "delete": "removes feeds"},
    # Read allowed on Normal, as Reader's: a podcast's texts are the public web. Its tools take no address, only what
    # Apple's directory or the library has (plugins/podcasts/lib/claude.py, #5742)
    "podcasts": {"name": "Podcasts", "glyph": "podcast", "app": True,
                 "read": "sees your podcasts, their episodes, Up Next and how far you are, and finds podcasts (the search words go to Apple)",
                 "modify": "subscribes, changes Up Next and plays an episode",
                 "delete": "unsubscribes"},
    # Read allowed on Normal: places and routes are the public map's. Where the user goes isn't: a choice of its own, off
    # there as Contacts' addresses are, and where their Locations are never (plugins/maps/lib/claude.py, #5934)
    "maps": {"name": "Maps", "glyph": "map", "app": True,
             "read": "finds places, addresses, directions, accidents and road works (search words go to Photon, a route's start "
                     "and destination to FOSSGIS)",
             "modify": "saves places to your Maps favourites",
             "options": [
                 {"id": "favourites", "name": "Your favourites",
                  "on": "Claude sees the places you saved in Maps, with their addresses and notes. It knows the "
                        "names of home, work and other locations used for reminders, but never where they are, nor a favourite saved at one.",
                  "off": "Claude doesn't see what you saved in Maps and can't get directions to a favourite by its name."},
                 SECRETS]},      # a favourite's note may have a door code
    "deck": {"name": "Deck", "glyph": "disc-3", "app": True,
             "read": "sees what plays, your taste and Curated's history, searches music and albums (the search words go to Spotify)",
             "modify": "plays, queues, pauses and skips, likes songs, writes your taste and a Curated list"},
    "ferry": {"name": "Ferry", "glyph": "smartphone", "app": True,
              "read": "sees whether Ferry is on, your devices and the box",
              "modify": "sends files or a text to your devices",
              "options": [SECRETS]},
    "home-assistant": {"name": "Home Assistant", "glyph": "house", "app": True,
                       "read": "reads your devices and sensors, and Home's pages",
                       "modify": "switches devices, runs scenes and automations, writes scripts and automations, "
                                 "arranges Home's pages",
                       "options": [
                           {"id": "unlock", "name": "Unlock and open",
                            "on": "Claude may also unlock a lock, open a cover (a door, a gate, blinds) and "
                                  "disarm an alarm, on the card.",
                            "off": "Claude only locks, closes and arms, and runs or writes nothing that would open: "
                                   "unlocking, opening and disarming are yours to do."},
                           {"id": "automations", "name": "Turn automations on or off",
                            "on": "Claude may also turn an automation on or off, change or delete one: one turned "
                                  "off stops running by itself.",
                            "off": "Claude runs an automation and makes new ones, but can't turn one on or off, "
                                   "change or delete one, so one that guards (a leak alarm) keeps working."},
                           {"id": "presence", "name": "Presence and location",
                            "on": "Claude reads presence, occupancy and motion sensors too, and where your phones "
                                  "are (Home Assistant's app: address, distance, Wi-Fi): whether anyone is home goes "
                                  "to Anthropic.",
                            "off": "Claude doesn't get presence, occupancy or motion sensors, nor where your phones "
                                   "are: they tell whether anyone is home."},
                       ]},
    # Messages for the user to look at later (#3132, docs/inbox.md): mostly Claude's own sessions', so reading and
    # leaving them is allowed on Normal (a session reads its own to add to one); apps may write there too, hence secrets
    "inbox": {"name": "Inbox", "glyph": "mailbox",
              "read": "lists the messages in your Inbox",
              "modify": "leaves you a message in Inbox, with files and buttons, and adds to one it left",
              "options": [SECRETS]},
    "notifications": {"name": "Notifications", "glyph": "bell-ring",
                      "read": "reads the latest notifications of every app, and the reminders waiting",
                      "modify": "sends you a notification or sets a reminder, turns Do Not Disturb on or off",
                      "options": [
                          SECRETS,
                          {"id": "apps", "name": "Apps whose notifications Claude doesn't see", "list": True,
                           "hides": True, "offer": "notifications", "item_words": "an app's name",
                           "words": "Their notifications aren't among the latest Claude reads: the name a "
                                    "notification shows, exactly (a web app's may vary). Mail's of the mail "
                                    "Access › Mail blocks aren't either.",
                           "on": "Claude doesn't see its notifications.",
                           "off": "Claude sees its notifications."},
                      ]},
    # The signal bus (config/signals, #3755): the catalogue, what happened lately (only what the other areas let it
    # read: catalog.visible), the rules and the alarms. A rule always shows whole on a card before it is made
    "signals": {"name": "Signals and rules", "glyph": "zap",
                "read": "reads the signals Nightdrive sends, the latest of those the other areas let it read, your rules "
                        "and the alarms up",
                "modify": "makes rules, each shown whole on a card first (one that runs a command asks each time), "
                          "removes them, acknowledges alarms"},
    "appearance": {"name": "Appearance", "glyph": "palette",
                   "read": "sees your wallpaper and theme",
                   "modify": "changes the wallpaper, theme, colour, night light and bar style"},
    "sound-display": {"name": "Sound and display", "glyph": "volume-2",
                      "read": "reads the volume, outputs, screens, network, locations, Bluetooth, battery and the computers to wake",
                      "modify": "sets the volume, output and brightness; a screen's scale or resolution, Low Power Mode, the network off; adds locations; wakes another computer",
                      "delete": "removes locations"},
    "screen": {"name": "What's on screen", "glyph": "scan-eye",
               "read": "takes a picture of a window on screen and looks at it; sees your latest screen recording's name",
               "modify": "saves a picture of the screen in Screenshots, records the screen into Videos (both always ask)",
               "options": [
                   {"id": "apps", "name": "Apps it sees without asking", "list": True, "offer": "windows",
                    "item_words": "a window class",
                    "words": "When reading asks, Claude takes a picture of these apps' windows without the card. "
                             "Password managers and private windows never, listed or not; a password manager's "
                             "browser popup is part of a listed browser's window.",
                    "on": "Claude sees its windows without asking.",
                    "off": "Claude asks first."},
               ]},
    "apps-files": {"name": "Apps and files", "glyph": "folder",
                   "read": "lists your open windows, your Claude Code sessions, the newest files in your folders and "
                           "their earlier versions in the backup",
                   "modify": "opens apps, files and web addresses, brings a window forward, copies text to the clipboard; makes folders, moves and "
                             "renames files (a folder, or many files, asks); brings back a file's earlier version from the backup beside it; schedules a command or a message to "
                             "Claude for later (always asks) and cancels one",
                   "delete": "moves files to the trash",
                   "options": [
                       # #1849: the one limit every tool with a path keeps (config/hypr/scripts/files › checked)
                       {"id": "folders", "name": "Folders Claude can use", "list": True, "offer": "folders",
                        "item": FOLDER_ENTRY, "item_words": "a folder in home (~/Projects)",
                        "words": "Claude opens, finds, moves, trashes and sends files (Ferry, a new wallpaper) only in "
                                 "these folders and those inside them, wherever a link points; hidden files never. "
                                 "~/Projects isn't on Normal's: code and its keys. Notes and Mail keep their own. "
                                 "Ferry, the wallpaper and Mail's saved attachments keep to it also when Apps and "
                                 "files is No.",
                        "on": "Claude may use the files in it.",
                        "off": "Claude can't use its files."},
                   ]},
    # Printers on this network (#3688, docs/printing.md): printing is an act tool, so it asks on the card whatever
    # Modify says, as it uses paper and lands on a tray others may see. Its path keeps Apps and files' folders
    "printing": {"name": "Printers", "glyph": "printer",
                 "read": "sees the printers on this network, their toner and paper, and the print jobs",
                 "modify": "prints a file from the folders it may use and cancels a print job, always on the card"},
    "software": {"name": "Software", "glyph": "package",
                 "read": "searches software, its details, what an install would change and what updates wait",
                 "modify": "installs packages, Flatpaks and Nightdrive's plugins, runs the updates",
                 "delete": "removes packages and Flatpaks",
                 "options": [
                     {"id": "any_source", "name": "Install from any source",
                      "on": "Claude may also install from repositories you added (RPM Fusion, COPRs, others) and "
                            "Flathub apps whose publisher Flathub hasn't verified, on the card.",
                      "off": "Claude installs only from Fedora's own repositories (and Nightdrive's) and Flathub's "
                             "verified apps: the rest is yours to install from the Launcher."},
                     {"id": "nightdrive_packages", "name": "Remove what Nightdrive needs",
                      "on": "Claude may also remove a package Nightdrive installs (Hyprland, Quickshell, PipeWire, "
                            "Firefox…), on the card: the desktop could stop working.",
                      "off": "Claude can't remove a package Nightdrive installs, nor anything whose removal would "
                             "take one along."},
                     {"id": "any_plugin", "name": "Plugins from other repositories",
                      "on": "Claude may also install a plugin from someone else's repository, on the card: its "
                            "installer runs their code.",
                      "off": "Claude installs only Nightdrive's own plugins: another repository's are yours to "
                             "install."},
                 ]},
    # The web for Ask Claude (#2225, logs 4033-4035): its Read is Claude Code's own WebSearch and WebFetch, not a tool
    # of ours, so `builtin` names them for the window and ask-claude turns them on (`access.py value web read`). Only
    # Allow or No: in the background Claude Code can't ask about its own tools, and our card doesn't see them. In a
    # terminal Claude Code's own settings decide, as for its commands and files. Modify is web_download's (#2242)
    "web": {"name": "Web", "glyph": "globe",
            "read": "searches the web and reads pages in Ask Claude (in a terminal, Claude Code's settings decide)",
            "modify": "downloads files into a folder of its own, which it doesn't read back",
            "builtin": {"read": [{"name": "WebSearch", "title": "Search the web"},
                                 {"name": "WebFetch", "title": "Read a web page"}]},
            "choices": {"read": ["allow", "no"]}},
}


def name(area):
    """The row's name; a plugin's own area by its id in words (disk-usage → Disk usage)."""
    known = AREAS.get(area)
    return known["name"] if known else area.replace("-", " ").capitalize()


def glyph(area):
    return AREAS.get(area, {}).get("glyph", "puzzle")


def words(area, right):
    return AREAS.get(area, {}).get(right, "")


def options(area):
    """The area's own choices: [{id, name, on, off}], and list: True for a list."""
    return AREAS.get(area, {}).get("options", [])


def builtin(area, right):
    """Claude Code's own tools a right turns on, not Nightdrive's (the web's WebSearch): [{name, title}]."""
    return AREAS.get(area, {}).get("builtin", {}).get(right, [])


def choices(area, right):
    """The values a right may have: Allow, Ask and No unless the area says fewer (the web's Read can't ask)."""
    return AREAS.get(area, {}).get("choices", {}).get(right, ["allow", "ask", "no"])
