# The web kit

Companion's twin of [the apps' kit](../../quickshell/kit/README.md) (#5512). What a view does is shared: the computer's
commands and the code both run (`lib/sharedjs.py` gives the page the desktop's JS: glyphs, wordmarks). How it looks is
written twice from the same parts: the QML kit on the desktop, the web kit in Companion (the iOS and Android apps, a
browser). A view on both sides is built from the twins of the same parts, so the two look and work alike.

**Where it lives.** The twins are files of Companion's page, `config/companion/web/` (the page and the apps load them
from there, so they stay beside the views that import them). This folder holds what is about the kit as a whole: this
README, the comparison page and its test. The web demos (`docs/demos/kit/desk.css`) draw the desk with the same colours.

**Names.** A twin is named by its kit part: its first lines say `Web kit: AppSidebar, …`, and it takes the part's
properties under the same names where the web has them (`title`, `label`, `glyph`, `count`, `selected` → `.on`,
`strong` → `.main`, `quiet`). `webkit_test.py` holds the table below, the markers and the kit's files in step.

## The twins

| Kit part | Web twin | What maps | Companion views using it |
|---|---|---|---|
| `AppSidebar`, `AppNavRow`, `AppNavSection`, `AppPageHeader` | `appframe.js` (with appframe.css) | `frameHtml({ title, label, actions, body })`: the sidebar's `title`; a row `.af-row` (`glyph`, `label` in its span, `count` in its b, `selected` as `.on`); a heading `.af-sec`; the head's `title` and `subtitle` by `setHead(root, name, count)`, its buttons as `actions`. Narrow, the sidebar is a drawer, on a phone a menu under the name; Tasks has its rows as its first page instead (`onNarrow`) | Tasks, Notes, Inbox, Deck, Reader, Studio, Forge, Recorder, Ask Claude, a session's view |
| `AppButton` | `app.css` `.pill` | plain `.pill`, `strong` `.pill.main`, `quiet` `.pill.quiet`; 44 px high for a finger (the kit's 28/36) | every view |
| `AppSearchField` | `floatsearch.js` | `searchHtml({ placeholder, value })`, `wireSearch(root, { find, delay })`: `returnPressed` and `edited` are `find`, Escape empties it; it floats at the list's foot | Inbox, Notes, Deck |
| `ClaudeThread`, `AppSendButton` | `writerow.js` | the field under a conversation, its buttons in a row under the words, and its Send (filled there; lit once there are words or a picture) | a task's conversation, a session's view, Ask Claude |
| `ClaudeThread` | `threadline.js` | a conversation's lines: your prompts, Claude's Markdown, steps folded | a task's conversation, a session's view |
| `ClaudeToEnd` | `toend.js` | the round ↓ while you read back, its glide; a long answer read from its start (`answerstart.js`); what is read back stays in place, also under a finger (`readback.js`, `keeplines.js`, `keptlines.js`) | a task's conversation, a session's view, Ask Claude |
| `ClaudeWorking` | `working.js` | Working as the log's last line, scrolled with it, while the turn runs | a task's and a project manager's conversation, a session's view |
| `ClaudePermit` | `askcard.js` (with question.js) | the card over the field: Deny, Allow, Allow for this session, a question's choices | a task's and a project manager's conversation, a session's view |
| `ClaudePermit` | `permission.js` | a permission request whole, Allow for this session (`KIND_SAID`) | Sessions' tiles, a session's view |
| `Markdown.js` | `markdown.js` | the same subset and rules (`liftCommands` for a question; `liftLines`, a command alone on its line, in every text); a bare address by `weblinks.js` (where it ends, `WebAddress.js`, is shared, as is a code block's indent, `CodeBlock.js`), which `threadline.js` (your own words) and Podcasts use too | Ask Claude, Inbox, Notes, a question, a task's note, conversations |
| `ClaudePasted.js` | `msgpics.js` | a picture in a message, `[Image: PATH]` | every field to Claude |
| `AppFileRefs` | `namedpics.js` | the pictures a text of Claude's names, thumbnails under it (the rule, `NamedPictures.js`, is shared); a tap opens `lightbox.js` | every conversation with Claude, a question |
| `AppFileRefs` | `sentpics.js` | the files sent with a message of yours, in its bubble: pictures small, in a place kept for them, others chips; a tap opens `lightbox.js` | every conversation with Claude |
| `Regional` | `region.js` | the clock's pattern (`Regional.time`) | every time shown |

Twins of one app's parts, not the kit's, name theirs in their first lines too: `card.js` (ClaudeConfirm.qml),
`lightbox.js` (Inbox's ImageViewer.qml), `taskrow.js` (Tasks' TaskLine.qml), `addedcard.js` (Tasks' AddedCard.qml),
`inboxbuttons.js` (Inbox's ActionButtons.qml), `deckrows.js` (Deck's Rows.qml).

## Colours and sizes

`web/app.css`'s `:root` has Theme.qml's colours by the same role names (`--bg`, `--card`, `--sel`, `--text`, `--accent`,
`--primary` …; the theme's own come with the state, `app.js`), and its text sizes by Theme.size's roles (`--fs-caption` …
`--fs-heading`), each a pixel larger. `webkit_test.py` fails when one changes without the other, as `docs/demos/kit/desk.css`.

## The comparison page

    python3 config/companion/kit/compare.py [OUT]

draws the frame's parts with both kits (AppSidebar with its rows and headings, AppPageHeader, AppButton and
AppSearchField; the conversation's twins are not on it yet), the same content (`specimen.json`), at a phone's (390), a
tablet's (820) and a window's (1280 px) width, and prints the page to open (`OUT/index.html`, default
`/tmp/nightdrive-kit-compare`): the desktop's from `Specimen.qml` in Quickshell offscreen, the web's over Companion's
demo page in a headless Chromium (`drive.mjs`). No window opens and nothing of yours is used but the fonts. It fails,
naming them, when a picture wasn't drawn (a class renamed on one side), and it writes only into a new or empty folder,
or one it made before. A new twin: its part in `Specimen.qml` and in `drive.mjs` under the same name, and in `PARTS`
(`compare.py`).

## Building a view

- A Companion view is built from the twins: a part the view needs that the kit has gets a twin here (named and marked as
  above), not a look of the view's own.
- An app with a Companion view changes it in the same change as the desktop's (CHECKLIST.md), and a change to a kit part
  with a twin changes the twin: compare the two with `compare.py`.
- Later: the rules for adapting (size classes; touch, pointer and keys) shared by both kits.
