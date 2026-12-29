# Notes

Your notes as Markdown files in `~/Notes`, in a window to read and write them: your folders and #tags on the left, the notes in the one you pick newest first, the note you pick beside them, ready to write in. Claude can find, read and write them too. They are plain files, so any editor, Files and a sync folder work with them as they are; [Nightdrive Hub](../../docs/hub.md#notes) keeps them the same on your computers, a rename and an edit made on two of them included.

![Notes: the folders and tags, the notes in the one picked, and a note with its list and task boxes](notes.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Notes' keys |
| ↑ ↓ or `j` `k` | Move in the list (`gg` ⇧G, `Home` `End`: the newest, the oldest) |
| `Tab`, `h` or ← | To the folders and tags (as `f`): `j` `k` pick one, `Tab`, `l` → or `Enter` back to the notes |
| Ctrl ↑ ↓ | From the list, the folder or tag before, after |
| `1` … `9` | All notes, a folder or a tag, by its place in the sidebar |
| ⌘K | Go to a folder, a tag or a note: type a few letters of its name, `Enter` (while writing ⌘K is a link) |
| `s` | Mark the note, or let it go; ⇧↑ ⇧↓ (⇧K ⇧J) mark on the way, ⌘A all, Ctrl-click one, ⇧-click up to it, `Esc` or a click on the list's free space lets go. `d`, `m`, `x` and a drag onto a folder act on the marked ones |
| `x`, then `v` | Cut the note (or the marked ones), then `v` (or `p`) in another folder moves them there; `Esc` lets a cut go |
| `/` or ⌘F | Search: the notes whose title or text has every word, the first line with them under each; the words are marked in the note. `Enter` or ↓ to the notes found, `Esc` back to every note |
| `n` or ⌘N | New note: it opens to write in, its title first after `# ` (New in the bar over the note too) |
| ⌘⇧N | New folder, in the folder picked (or the folder button by the title) |
| F2 or `r` | Rename, or click the title: write it where it is, Enter saves and Esc puts it back. The note's heading and its file name follow it |
| `m` | Move the note to a folder: type to find one, or a new name to make it (or drag the note onto a folder) |
| `f` | The folders and tags: ↑ ↓ pick one, `Enter` back to the notes, `d` or `Delete` removes an empty folder |
| `d`, `Delete` or ⌘⌫ | Move the note to the trash; Undo (⌘Z) in the notice puts it back |
| `Enter`, `l`, `o` or `e` | Write in the note: the keyboard goes into it, at its end (a click in the text puts it there too). `Esc` gives the keys above back, the note still open |
| ⇧Enter | Open the note in Apostrophe |
| ⌘S | Save now: it saves by itself a moment after you stop typing, and when you leave the note |
| `Space` ⇧Space | Scroll the note |
| ⌘J | Claude beside the note, the keys in its field; again, hide it |
| ⌘B | Hide or show the sidebars (while writing: bold) |
| Mouse back, or two fingers to the right on the touchpad | Narrow window: back to the notes |

- **Plain files:** a note is any `.md` file in `~/Notes`, its title its first heading.
- **Your folders and #tags** on the left: pick one for its notes.
- **Write where you read:** the note opens as it reads, ready to write in, and saves itself.
- **Tables and pictures** show as they will read; drop or paste a picture in.
- **File names follow titles,** so the folder stays tidy.
- **The Launcher** finds notes by title, folder or #tag.
- **Other editors welcome:** a save in Apostrophe or by Claude shows at once, and never writes over yours.

## With Claude

⌘J, or the robot in the window's top right corner, opens Claude beside the note you have open: "shorten this", "go on from here", "make tasks of this meeting", "what have I written about the summer trip?" (the notes it names are links). With text selected, it changes only that.

- Its change shows in the note at once, and ⌘Z in the note takes it back as one step. What you haven't saved is never written over: if you wrote meanwhile, Claude reads the note again first.
- It has only Notes' own tools and adding a task: no commands, files or web, and it can't delete a note. Passwords and codes in a note are hidden from it, and it can't change them, unless Notes' *Codes, card numbers and passwords* is on in Access ([more](../../docs/claude.md#codes-card-numbers-and-passwords)).
- A note or a task Claude makes shows as a card in the conversation; a click opens it (the task in Tasks). A note renamed or moved since says it is no longer there.
- The note you have open goes to Claude when you ask about it. Your other notes it reads, and any note it changes, only as Access allows (below).
- There is one conversation for all your notes, kept when you close Notes; ⋯ › New conversation starts over. It needs [Claude Code](../../docs/claude.md); without it the robot isn't there.
- ⌘V in Claude's field, or a drop on Claude, sends a picture with your message; in the note, it goes into the text as before ([more](../../docs/claude.md#claude-beside-an-apps-own-work)).

In Settings › Claude › Access, the Notes row lets Claude list (also by folder or tag), search and read your notes, and, with reads and changes, write a new note (in a folder too), add to the end of one, correct a place in one (only while the note is as Claude read it), rename one, move one to another folder and move one to the trash. Each change shows a notification with Undo; nothing is deleted for good.

**A folder Claude uses without asking:** right-click it in the sidebar › *Claude: full access* (or tick it in Access). In it and its subfolders Claude does all of the above with no card, and it has a small robot after its name while so. Keep there only what every Claude session may know; [more](../../docs/claude.md#notes).

## Details

- **A note** is any `.md` file in `~/Notes`, in subfolders too; hidden files and folders are left out. Its title is its first heading (`# …`), else its file name.
- **Folders** are the real folders in `~/Notes`; a link to a folder is left out. Picking one shows its notes and those in its subfolders, and New writes there; the folder button by the title makes one inside it. Below 960 px the folders hide: `f` or the button by the list's title shows them, and the search is a button there too (`/`, ⌘F).
- **A tag** is `#` and a word in the text (`#idea`, `#work/plans`; not a heading, a number such as `#2016`, code or a link). Picking one shows the notes that have it (`#work` takes in `#work/plans` too); ⌘ and a click on a tag in a note does the same.
- **Writing:** the note you pick opens ready to write in, as it reads, with no reading view apart from it; the keys above work until `Enter` or a click puts the keyboard in its text, and `Esc` gives them back. You write under its header (a click on the title renames the note): headings, bold, lists, task boxes and links formatted, their Markdown out of sight, and the file stays the Markdown you typed. Typing Markdown formats it as you go (`# `, `- `, `**bold**`). ⌘B and ⌘I make the selection, or the word at the cursor, bold and italic, or no longer; Ctrl+1 … Ctrl+6 make the line a heading of that level, Ctrl+0 plain text (the Ctrl key: ⌘ and a digit is a workspace). ⌘K makes the selection a link to a copied address, or on a link changes its address to the copied one, or with none copied takes the link away; ⌘ and a click opens it. `Enter` on a list item starts the next one, and on an empty item ends the list; `Tab` and ⇧Tab nest an item and take it back; ⌫ at a heading's or item's start takes its format first. A click on a task box ticks it. Selected text gets a bar over it for these and code, lists and quotes. ⌘⇧M shows the Markdown as it is, and back. ⌘C copies the Markdown. ⌘Z undoes each change as one step.
- **A Markdown table** (`| a | b |`, then `|---|---|`) shows as a table, its cells formatted and wrapped to the window. Put the cursor in it (a click, the arrow keys) to write in its Markdown; it is a table again once the cursor leaves.
- **Pictures:** a picture goes in the text where you drop it from Files, or at the cursor with ⌘V (a screenshot, a browser's Copy image, files copied in Files). It is copied into the note's folder and linked in the text as a Markdown picture, shown at its own size or the text's width; the cursor and ⌫ take it as one character, and a click shows it big. Moving the note to another folder takes its pictures along (one another note also shows stays, its link rewritten), and the trash takes them with the note, Undo bringing them back.
- **A note's file** is named after its title (`~/Notes/Title.md`). A new one is `Untitled.md` until you leave it; then, and whenever you change the heading of a note whose file name was its title, the file follows the heading. A file you named otherwise keeps its name. A new note left with nothing written in it is deleted.
- **The Launcher's search** (⌘Space) finds your notes by title, folder or #tag, and `Enter` opens one here; its New note row starts one. Settings › Launcher › Include notes leaves the notes out.
- **Apostrophe** is optional: ⇧Enter opens the note in it when it's installed (Install › Recommended), else in what opens Markdown here.
- **Saved elsewhere:** what another app saves meanwhile (Apostrophe, Claude) shows at once. If it changes the note while you have unsaved text in it, Notes doesn't write over it: Keep mine (⌘S) or Keep theirs. Closed before you pick, what you wrote goes into a new note in the same folder, "Title (not saved)". A note renamed or moved elsewhere while you write stays open under its new name; one trashed leaves what you hadn't saved in such a note.
- **Where you were:** after a restart, an update or a crash Notes opens on the same folder or tag, search and note, scrolled as it was. Closed by you (⌘W, ⌘Q, `notes quit`) it opens on the same folder or tag, its newest note shown.

## Signals

Notes sends `note.created`, `note.renamed`, `note.moved` and `note.trashed`, and `note.saved` 30 s after the last
save (so typing doesn't flood), each with the note's id (`note`), title (`name`), `folder` and `by` (`user` or
`claude`), for rules ([Signals](../../docs/signals.md)): "when I've written in the meeting notes, back them up".
Only changes made through Notes count, not saves in Apostrophe or another editor.

## In a terminal

| Command | What it does |
| --- | --- |
| `notes` | Open the window |
| `notes list`, `notes search WORDS` | The notes, newest first (`--folder F`, `--tag T`); the ones that have every word (`--folder F`, `--json`) |
| `notes folders` | The folders and tags, with how many notes each (`--json`) |
| `notes move NOTE FOLDER` | The note into the folder (`""` for the top), made if it isn't there |
| `notes mkdir FOLDER`, `notes rmdir FOLDER` | A new folder (`Work/Plans`); an empty one taken away |
| `notes find [WORDS]` | The window on its search, for WORDS or to type them in |
| `notes new [TITLE]` | The window on a new note to write in (without TITLE, its title is the first thing you write) |
| `notes read NOTE`, `notes show NOTE`, `notes edit NOTE` | A note's text; the note in the window; in Apostrophe. NOTE is its file name (`Work/Plan.md`) or its title |
| `echo TEXT \| notes create TITLE` | A new note, named after its title (`--folder F`: in that folder) |
| `echo TEXT \| notes append NOTE` | The text added to the end of a note |
| `echo TEXT \| notes write NOTE` | The note's whole text replaced, as the window saves (`--expect MD5`: only while it is still that text) |
| `echo JSON \| notes correct` | Places in a note changed: `{"note": …, "rev": …, "edits": [{"old": …, "new": …}]}`, `rev` from `notes read NOTE --json`; refused when the note has changed since |
| `notes rename NOTE TITLE` | A new title: the note's heading (`# …`, added when it has none) and its file name, in the same folder |
| `notes trash NOTE` | The note to the trash, where Files puts it back |

`NOTES_DIR` points the command and the window at another folder.

Keys: Hyper N
