# Story

A writing app for stories, with Claude as your helper on the right. Each story is a folder of Markdown files in `~/Documents/Stories`: an overview of what the story is, a file for each character, and the story itself in a tree on the left: groups in groups as deep as you like (chapters, the days in each, the story and dialogue files of a day), in the order you give them. The file you pick is written in the middle, with the same Markdown help as Notes, and the story's own Claude is on the right: ask it who someone is or what fits the story.

![Story: a story's chapters, days and files in a tree on the left, a dialogue being written in the middle](story.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Story's keys |
| ↑ ↓ or `j` `k` | Move in the tree, each file opening as you go (`gg` ⇧G, `Home` `End`: the first, the last; `1` … `9`: a row by its place) |
| ← → or `h` `l` | Fold a group, unfold it (← on what is in one: to its group); a click on a group's icon does the same |
| `Tab`, `Enter`, `o`, `e` or `Esc` | Write in it; a group gets a text of its own (`Esc` in the text: back to the tree) |
| `n` or ⌘N | New file after the one picked, beside it: a new day after a day, a new file after a day's file |
| ⇧N, `a` or ⇧⌘N | New file in the one picked: a file in a day (a file picked becomes a group) |
| F2 or `r` | Rename: the file, and its heading if it was the old name |
| ⌥↑ ⌥↓ | Move up, down |
| ⌥→ ⌥← | Move into the one above, and out of its group again |
| `d`, `Delete` or ⌘⌫ | Move to the trash; Undo (⌘Z) in the notice puts it back in its place |
| `s` or ⌘O | Another story, or a new one |
| ⌘K | Go to a file, in a folded group too, or to another story: type a few letters of its name, `Enter` (while writing ⌘K is a link) |
| ⌘B or ⌘\ | Hide or show the tree (while writing ⌘B is bold) |
| `c` in the tree, ⌘J | To Claude's field (its question, when it asks one); ⌘J again hides Claude |
| ⌘End in Claude's field, the round ↓ | Claude's conversation back to its newest line; read back, new lines don't pull it down |
| `Esc` in Claude's field (`←` in an empty one) | Back to the tree; ↑ in the empty field changes your message still queued |
| ⌥⏎, ⌥⌫ or ⌘⌫ in a draft's line | Accept the line as your text, reject it; with ⇧ the whole draft |
| Mouse back, or two fingers to the right on the touchpad | Narrow window: back to the tree |

- **A story is a folder** of Markdown files: its overview, a page for each character, and chapters in a tree.
- **The tree is your folders,** in the order you give them, so the story reads the same in Files or any editor.
- **Writing as in Notes:** the Markdown out of sight, saved a moment after you stop typing.
- **Claude knows the story:** it reads the overview and the characters before it answers.
- **Claude's drafts,** gone through line by line: accept or reject a line, or the whole draft.
- **Pictures** in the text and on a character's page, which Claude looks at too.

## Details

- **A new story** gets its folder with `Overview.md` (what the story is, which Claude reads beside the text) and `Characters/`. Every story is a folder in `~/Documents/Stories`, and Story opens the one you had last.
- **The tree on disk:** the folders are the tree: a group is a folder (`Chapter 1/Day 1/`), its files are in it, and its own text, when it has one, is the file named after it inside (`Chapter 1/Chapter 1.md`). So the story reads the same in Files or any editor, and two days can each have their `Dialogue.md`.
- **The order** at every level is kept in the story's `.story.json`, not in the file names. Adding something in a file makes it a group: `Day 1.md` becomes `Day 1/Day 1.md`, its text kept. Moving a file or group moves it on disk, with all in it.
- **Added elsewhere:** files and folders (Files, Claude) come last in their group; one removed leaves the tree.
- **Writing** is Notes': the text as it reads, its Markdown out of sight (⌘⇧M shows it), `Enter` going on with a list, ⌘B ⌘I ⌘K, Ctrl+1 … Ctrl+6 headings and Ctrl+0 plain text, and a bar over selected text for headings, lists, quotes and code. It saves by itself a moment after you stop typing. A change made elsewhere shows at once; if you have unsaved text then, Keep mine (⌘S) or Keep theirs. Closed, or another file picked, before you choose, what you wrote goes into a new file, "Title (not saved)".
- **Claude:** each story has one Claude conversation, kept when you close Story: it works in the story's folder and reads `Overview.md` and `Characters/` before it answers about the story. It knows them from the story's `.claude/CLAUDE.md`, made with the story (or with its first question) and yours to add to; it writes only when asked. ⋯ starts a new conversation; the robot in the top right corner hides the pane and brings it back, as ⌘J does. It runs as Tasks' sessions do (Tasks' `tasks chat`): what Claude would run that needs your OK comes as Allow and Deny over the field. A message you hadn't sent is kept too, over a crash as well. A picture pasted with ⌘V in its field, or files dropped on it, go with the message, and don't become the story's.
- **Drafts:** what Claude writes, when you ask ("write a first draft of Jack and Darlene's first talk"), comes in as a draft with an id, marked in the text as a tinted card (its markers hidden but with the cursor on them): Accept at its top right takes it whole as your text, Reject takes it out, and ✓ ✕ beside a line (⌥⏎, ⌥⌫) take that line alone, so you can go through it line by line. ⌘Z undoes either. Its id in Claude's reply (d3) is a link to it, and Claude changes a draft by its id ("make d3 shorter"), never your own text unless you ask. Each new draft is a card in the conversation, with its file, line and length; a click shows it, and once accepted or rejected it says No longer here.
- **Pictures in the text:** a picture goes in any text where you drop it from Files, or at the cursor with ⌘V (a screenshot, a browser's Copy image). It is copied into the story's `Images` folder (not a group in the tree) and linked in the text as a Markdown picture from the story's folder (`Images/name.png`), so the text keeps it when moved; a click shows it big.
- **A character's page** has its pictures in a row over its text: ＋ (in the title's line while it has none) or a drop from Files on the title or the row adds them, a click shows one big, and under the pointer ‹ › move one in the row and × moves it to the trash. They are files beside the character's, named after it (`Characters/Jack.jpg`, `Jack 2.png`), and go with it when it is renamed, moved or trashed (but not one another file's text shows, nor one from elsewhere in the story, which stays where it is); their order is kept in `.story.json`, and its text doesn't change. Claude knows the story's pictures (the characters' and those shown in the text) and looks at them when you ask how someone looks.
- **A draft on disk** is plain Markdown that reads anywhere: its text between `<!-- draft d3: Its title -->` and `<!-- /draft d3 -->`, which a Markdown viewer hides. An id is never given twice in a story.
- **Where you were:** after a restart, an update or a crash Story opens on the same story and file, its cursor, scroll and folded groups as they were. Closed by you it opens on the same story and file, the text at its end.
- **A narrow window:** the parts take turns: up to 860 px the tree and Claude beside the text (Claude comes with ⌘J, the tree with `Esc` or ⌘\), and below 620 px one at a time: `Enter` shows the text, `Esc` or ← the tree, ⌘J Claude and, in its field, what you came from.
- **A right click** on a row has the same: write, new file after it or in it, rename, move, trash.

## Commands

| Command | |
| --- | --- |
| `story` | Open Story, or bring it forward |
| `story new NAME`, `story projects` | A new story; the stories, `*` the open one |
| `story show NAME` | Open Story on that story |
| `story -p NAME tree` | A story's groups and files in their order (`create`, `note`, `rename`, `move`, `trash`, `read`, `write` too: `story help`) |
| `story -p NAME drafts` | Claude's drafts: id, file, line, title (`draft FILE --title T` makes one from stdin, `draft --replace ID` changes one) |
| `story -p NAME images [ID]` | The story's pictures, whose each is; with ID that one's, in order (`--add FILE…`, `--remove IMAGE`, `--move IMAGE --to N`) |
| `story -p NAME chat show` | The story's Claude conversation (`chat say -- TEXT` a line to it; `stop`, `new`) |
| `story install` | Story among the desktop's apps (`uninstall` takes it out; the stories stay) |
| `story restart`, `story quit`, `story log` | After a change to the app; quit; its log |

The commands that answer with something take `--json`.
`STORIES_DIR` points the command and the window at another folder.

Needs: python3, and Tasks (its Claude runs through it) with Claude Code
