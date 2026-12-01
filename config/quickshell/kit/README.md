# The apps' kit

The parts Nightdrive's own apps (Mail, Deck, and the ones to come) are built from, so they look and work alike: a sidebar
with the app's name, rows that are picked the same way, the same buttons, tips and key sheet. Each app is a Quickshell
config of its own (`plugins/<app>/app/shell.qml`, run with `qs -p`), and links this folder into it:

    ln -s ../../../config/quickshell/kit plugins/<app>/app/kit

and imports it with `import qs.kit`. The kit's parts use `Theme` and `Icons` through `import qs`, so the app links those
two into its own folder as well (`Theme.qml`, `Icons.qml`), and whatever else of the desktop's it uses (`TouchScroll.qml`).

Every part takes the app's look as `c`: make one `AppLook { id: c }` in the window, and pass it on (`c: win.look`, with
`readonly property QtObject look: c` on the window, for parts in files of their own that don't see the window's ids).

Text sizes and weights come by role, never as numbers: `font.pixelSize: Theme.size.body`, `font.weight:
Theme.weight.medium` (the roles: `Theme.qml`). They are Tasks' sizes, drawn for Inter, the UI's font (`c.font`); another
font chosen in Settings › Theme › Font gets a scale and a weight shift with them, so it looks the same size. `c.mono`
(JetBrains Mono) is for what is typed as is or lines up in columns: code, paths, commands. An icon's glyph keeps its pixels.

| Part | What it is |
|---|---|
| `AppLook` | The colours (the desktop's theme, the terminal's background behind the window, shades from it: `raised`, `line`, `divider`, `hover`, `faint`; `textSel` and `textSelText` for selected text) and the room: `pad`, `top`, `radius`, `titleSize`, `mono`; `compact: win.width < 900` tightens them for a small window. Tasks' values (#3885) |
| `AppSidebar` | The sidebar: the app's name (`AppTitle`) level with the view's header (or at `titleY`: Tasks, level with `AppPageHeader`), a column of rows on a raised ground, a line on its right; `titleItems` at the title's right (`titleHovered`: Mail's gear shows only then), `titleRightMargin` from the edge (Tasks: `navButtonsRight`, the rows' + and count column); `headerLine` a line under the header, level with the view's (a search there: Notes) |
| `AppAccountBar` | The accounts at the sidebar's foot under a line: each one's label and count, a click picks one (`picked`); one account is its label alone |
| `AppTitle` | The app's name in the monospace with the wordmark's block cursor: "Mail█". A name listed in `Wordmarks.js` is drawn from its SVG in `wordmarks/` (the font outlined, as the logo is); others stay text. A new app's name: add it to `NAMES` in `logo/app_wordmark.py` and run it (needs fonttools) |
| `AppNavRow` | A row of the sidebar: glyph, name, count; `selected`, `dropTarget`, `active` (the keyboard is in the sidebar), `glyphColor` (a project's, a calendar's); lower and closer to the edges when `c.compact` |
| `AppNavSection` | A heading among the sidebar's rows (Projects, Folders), with a button at its right when given a `glyph` (`clicked`) |
| `AppOption` | ⌥ + a character key with a Mac layout, whose ⌥ Qt doesn't see as Alt (⌥2 comes as "@"): hand it the presses and releases (`pressed(e)`, `released(e)`), then `alt(e)` and `key(e)` (⌥2's key is `Qt.Key_2`). ⌥ + an arrow or ⏎ comes as Alt from Hyprland (`hypr/option-keys.lua`) |
| `AppPointer` | In the window's RowLayout: the pointer moving hides the keys' frame (`c.keyboard`: the app's key handlers call `c.moved(e)`, which only Tab and the arrows turn on) and brings back the hover colour any key put away (`c.pointerAway`: `AppRow`, `AppNavRow`) |
| `AppRow` | A list row's ground, for a `ListView` delegate: `selected`, `marked` (the keyboard's place, list not focused), `checked` (marked for what the keys do next, as Files' marked files: a bar in the theme's colour, `c.checked`, stronger when also selected), `active` (the keys are here: a frame) |
| `AppPageHeader` | A page's top: its name big (`c.titleSize`, its capitals level with the sidebar's name), a `glyph` in its colour before it, a `subtitle` under it (`clickableSubtitle`), buttons at its right (its content); `titleShown: false` leaves the place to a search (`nameItem`) |
| `AppButton` | A pill with a glyph and a label (Play, New task): plain, `strong` (filled with the theme colour: the one the view leads to) or `quiet` (no ground till the pointer); `tinted` on a coloured card; `large` a page's size (36 px; else 28, a toolbar's); `on`, `busy` (the glyph turns), a tip with its key (`tipAlign`), `cap`: a key as a cap in the pill, after the label ("▷ Start [S]") |
| `AppBarButton` | A frameless button of the bar over a view (Mail's message, Notes' note): glyph and name, dim until hovered; `strong` for what Enter does; `compact` keeps the glyph alone, `glyphSize` (14) for a bar of glyphs alone, a tip with its key (`tipAlign`) |
| `AppIconButton` | A glyph-only button (Back, Settings) with a tip (`tipSide`, `tipAlign`); `hitSize` makes its pointer target larger than the button drawn (Tasks: 44) |
| `AppSegments` | One of a few that go together as one framed switch (Week \| Month): `options` `[{ label, glyph, tip, keys }]`, `current`, `picked(i)`; the fill slides to the picked part, `compact` shows the glyphs |
| `AppSearchField` | The search glyph and a field; Return, ↓ and Esc come out as signals; `keyFilter` sees each key first |
| `AppPanel` | A card over the dimmed window (settings, a question, a first start); a click outside comes out as a signal. Never taller than the window: its content scrolls, and its last row of `AppPanelButton`s stays in sight under it. `cardTop`, `padX` `padY` and `cardRadius` give a panel its own place and room (AppPrompt); `bare` makes the card a whole window of its own, moved by a drag on it (Tasks' New task) |
| `AppPanelButton` | A panel's answer (Create, Cancel): its keys in the theme colour, then the word; `strong` for the one Return gives |
| `AppConfirm` | A yes-or-no `AppPanel` before what can't be undone: `question`, `detail`, `action`; Return yes, Esc no; `other` a second answer on Ctrl+Return (`otherChosen`) |
| `AppPrompt` | An `AppPanel` that asks for a name: `ask(title, initial, then, pickTo, hint)`, the question as a heading over a big field with the text picked (only up to `pickTo` when given, -1 all: a name without its suffix), the hint under it; `then` gets it trimmed. `altLabel`, set when it is made, adds a second answer on Shift+Return, `ask(…, hint, alt)` (Tasks' Add and do), and `thirdLabel` beside it a third on Ctrl+Shift+Return, `ask(…, alt, third)` (Add and open), shown as buttons under the field (`okLabel`, Add); `buttons`, set when it is made, shows `okLabel` with Cancel instead (Tasks' Save) |
| `AppMenu` | A small menu floating at a row, with a search over its rows (Files' Open with), no scrim: `open(anchor, items)` with `[{ text, detail, icon, glyph, section, checked, note }]` (icon a theme name or a path, glyph an Icons name, section a heading; a setting's row: `checked` a switch in that state, `note` a quiet second line on what it means), `title`, `hint` with `hintKeys` as caps before it, `search: false` for a short menu of actions with no search line; ↑ ↓, ⏎ or a click `picked(item, modifiers)`, Esc or a click outside `closed()`. Drawn over the window, under the anchor or above it, inside the edges |
| `AppField` | A labelled text field in a frame for the panels, with a `hint` ("GB"); typing into a read-only one comes out as `refused`; `keyFilter` sees each key first, for a part built on it |
| `AppDatePicker` | An `AppField` for a day, the region's way (5.11.2026, 11/5/2026), typed or picked from a month grid (`AppMonthGrid`) that opens on a click, its calendar glyph or ↓: ← → a day, ↑ ↓ a week, PgUp PgDn a month, ⏎ picks, Esc closes. `day` is the text read back ("YYYY-MM-DD", "" when unreadable; a day without its year takes `base`'s), `set(day)`, `picked(day)`. The grid is drawn over the window, below or above the field, its days lower in a low window, so a scrolling panel doesn't cut it |
| `AppMonthGrid` | A month of six weeks in the region's week order, the month's name between its arrows: `cursor` (the keys' day, its month shown), `picked`, `clicked(day)`, `monthMoved(n)`. Holds no keys: `AppDatePicker`'s field does |
| `AppTextArea` | A labelled text of a few lines in a frame (a task's note): ⏎ a new line, Ctrl+⏎ `save`, Tab the next field |
| `TextKeys` | ⌥ word keys in a text field, as on macOS: ⌥← ⌥→ by word, ⇧ selects, ⌥⌫ ⌥⌦ delete a word (Qt moves by word only with Ctrl). Every `TextInput` and `TextEdit` the user types in hands it its presses first: `if (TextKeys.key(e, field)) return`. The words are `Words.js`'s, the launcher's too |
| `AppText` | A read-only text that can be selected with the mouse, in place of a `Text` (a conversation, a note): `content`, `rich` (HTML from `Markdown.js`, else plain), `lineHeight`, `links` (plain text: its web addresses become links); a click on a link always reaches `onLinkActivated` (TextEdit alone misses one that moves a pixel), a drag selects instead of scrolling. It never takes the keyboard, so the window copies: `if (AppSelection.isCopy(e) && AppSelection.copy())`. One selection shows at a time (`AppSelection`, `.text`). No elide or `maximumLineCount`: cap its height and clip. `linkMenu`: a right click on a link opens that `AppLinkMenu` |
| `AppLinkMenu` | A right click on a link (Mail's message, Tasks' conversation): an `AppMenu` at the pointer with Open Link and Copy URL (a `mailto:`: New Message, Copy Email Address; another kind: Copy URL alone), the address under the rows. One per view, given to its `AppText`s as `linkMenu` (another `TextEdit`: `at(text, pos)` from a right-button `TapHandler`); `openLink` the app's own way to open (default `Qt.openUrlExternally`), `copied()` for its toast. Copies through `ClipCopy`, so the app links `ClipCopy.qml` too |
| `AppChips` | One of a few as chips in a row (the list a task goes in): `options` `[{ id, name, color? }]`, `picked`; ← → move it |
| `AppCheck` | A box to tick and its word (Important): `on`, Space or a click turns it (`toggled`), ⏎ `accepted` |
| `AppEmpty` | What a page or pane says while it has nothing to show, centred: a first line (`title`) and what to do next (`text`, faint; `danger` for an error), wrapped at `most` (400 px) however wide the pane (`room`: the width it may take) |
| `AppNote` | What went wrong, at the foot of the page, in the danger colour, until ✕; two lines at most |
| `AppToast` | What just happened, in a rounded card at the top of the window: `show(text, { sticky, danger, duration, action, run })`, or several buttons with `actions: [{ label, run }]` (Open, Show in folder), gone after 4 s (a failure 8 s, one with an action such as Undo 7 s), sticky until the next; a click dismisses it, `act()` runs the first action for a key (⌘Z) |
| `AppKeyAction` | A key in a box and a word to click: "⏎ Set up with Claude" |
| `AppAudio` | Plays a sound file through ffmpeg into PipeWire, no visuals: `path`, `duration` (the caller knows it), `app` and `title` (its names in the Sound menu); `play()`, `pause()`, `toggle()`, `seek(t)`, `skip(d)`, `stop()`, `command(file, from)` (its ffmpeg arguments), `position`, `progress`, `playing`, `failed(text)`; pause, a seek and a new path stop ffmpeg at once (SIGKILL). Recorder's player, Inbox's sound files, Files' previews |
| `Tip` | A button's tip: what it does and its key; shown, it draws over the whole window and stays inside it |
| `Spinner` | A turning glyph while something runs in the background (Mail's fetch), shown at least a moment; a tip says what runs |
| `KeyCap` | Keys as caps: "⌘N  c" is [⌘][N] [C]; a letter is always a capital, so Shift is written: "⇧G", not "G"; "gg" is [G][G] (`or`: a "/" between the alternatives), words in braces plain text ("⏎ {on a program}"); `tint` colours them, `capSize` (22) makes them smaller |
| `Key` | One key cap, Raycast's way: a square a little lighter than its ground, a name (esc, HYPER) wider. The launcher uses it too (`import qs.kit as Kit`) |
| `KeySheet` | The window's keys, on ? and Ctrl+?: `groups` `[{ title, keys: [[key, what], …] }]`. A wide window splits the groups into columns, in order and balanced, so the sheet fits without scrolling; a narrow one shows one. In a column every description starts on one line |
| `PressGuard` | In a layer over the window (`AppPanel`, `AppMenu`, `KeySheet` have one): a click on it goes no further, as Qt 6 lets a press a handler in the layer saw reach the handlers under it too. A layer that closes on a click outside closes on the click, not the press |
| `Regional` | Dates and times the user's way (Settings › Region, `regions.json`): `format(dateOrIso, "short" \| "day" \| "medium" \| "long" \| "time" \| "month")` (3.11.2026, Tue 3 November 2026; 11/3/2026 in the US), `time("14:30")`, `relative(date)` (a list's "when": the time today, Yesterday, the weekday this week, then the day: 9:30, Tue, 28.10.), `range(a, b)` ("2 – 8 Nov 2026"), `parse(text, baseIso)` and `parseTime(text)` back to "YYYY-MM-DD" and "HH:MM" ("" when unreadable), `weekStart`, `weekdays`, `h24`, `example`. Names stay English. A singleton over `Dates.js`, whose pure functions take the region as an argument |
| `Markdown.js` | Markdown as HTML for a rich-text `Text` in the theme's colours: `html(md, c)` (headings, lists and task boxes as `box:N` links, quotes, code, rules, pipe tables in `MarkdownTable.js`, bold, italic, links, #tags as `tag:NAME` links); HTML in it shows as text, and only web and mail links are links. `mark(html, words, c)` marks a search's words. Notes' reading view, Inbox's messages; tests in `markdown_test.py` |
| `Scroll.js` | Touchpad scrolling the macOS way, for `TouchScroll.qml` (the desktop's, which every app links and puts in each `ListView` or `Flickable`): slow fingers move the content pixel for pixel, quick swipes further, it glides after a lift and stops when the fingers move again; a mouse wheel keeps Qt's own. Every tunable value is in its `TUNING`; tests in `scroll_test.py` |
| `region.py` | The same region for an app's Python (notifications, a command's output): `current()` (the region's entry: `short`, `day`, `time`…), `fmt(date, pattern)`. Found through the app's `app/kit` link (`sys.path`), as Tasks' and Calendar's `lib` do |
| `keyring.py` | Whether the login keyring is locked, for a sync's `ExecCondition` (exit 0 when locked; `is_locked()` from Python), so a password command doesn't pop up gnome-keyring's prompt before the login. Run as `python3 "$APP_DIR/app/kit/keyring.py"` (Mail's, Contacts' and Calendar's `keyring-locked`) |

The app's command (`nightmail`, `deck-window`) sources `kit/app.sh` through the same link, after setting `QS_DIR`,
`APP_TITLE` (the window's title) and `APP_IPC` (its IpcHandler's target): it starts the window or brings it forward,
waits for it to answer over IPC (`open_ready`, `ipc …`; `open_ipc …` sends the call before an open window comes
forward, so what it opens is drawn by then; an app whose closed window only hides, as Tasks, shows it again with
its IPC `reveal`, which answers "shown", before anything starts it again), and `app_command` does what every app's command does: open (the
default), restart, quit, log and settings. The app's own commands come first in its case.

The parts hold the look; what the app shows in them, and what its keys do, stay in the app. When an app needs a part to
do a little more, give the part a property with the old behaviour as its default, so the other apps don't change.

A change here reaches every app at once: check each one (`nightdrive sandbox`, then compare screenshots before and after).
Quickshell keeps the old version of a part in its own file until the app restarts.
