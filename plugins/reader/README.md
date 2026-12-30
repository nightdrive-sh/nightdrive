# Reader

Your RSS and Atom feeds read like a magazine, and your books and magazines beside them. Paste a site's address and Reader finds its feed. New puts the stories of the last days on a front page, the most important ones biggest, and a story opens as an article in columns that you turn a page at a time, in a large serif. EPUB books are set the same way, a chapter at a time; a magazine's PDF opens as its printed spreads.

![Reader: the New front page, a winter week in the fells as the big story beside three others, and the feeds on the left](reader.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Reader's keys |
| Arrows or `h` `j` `k` `l` | On the front page, the story that way; → from the right edge goes on to the next page, ← from the left to the one before (↓ `j` from the bottom row and ↑ `k` from the top one too; held, they stop there), and ← on the first page (or from the list, or the shelf's first book) to the sidebar: there ↑ ↓ `j` `k` open the row above or below, and → `l` come back. In the list, ↑ ↓ pick a story, and → `l` go to the story beside it, where ↑ ↓ `j` `k`, `Space` ⇧`Space` and PgUp PgDn scroll it (`Esc` or ← come back) |
| `Tab` | Between the sidebar and the page, an article or a book too |
| `PgUp` `PgDn` or `Space` ⇧Space | Turn the page: the front page's or the article's (a short two-finger swipe sideways on the touchpad or the wheel too, and a click in the article's margin) |
| ← → ↑ ↓ | In an article, the page; ← on an article's or a book's first page goes back to the list or the shelf |
| `Enter` | Read the story (in the whole window, from the list's pane too), open the book (`l` too on the shelf) |
| `Esc` or `h` | Back to the front page or the shelf |
| Mouse back, forward, or two fingers sideways on the touchpad (over pages they turn the page) | Back as `Esc` (from an article, a feed opened on the Feeds page, the page, a book); forward goes again to where the last back came from, until something else is opened |
| `[` `]` | In an article: the story before or after; in a book, the chapter |
| ⌘K | Go to a feed, those under More too, Read later, Saved or the library: type a few letters of its name, `Enter` |
| `t` | A book's contents |
| `z` | A magazine's page bigger (or a double click), and back |
| ⇧F ⇧L | The stories as a front page or a list (the switch at the header's right) |
| ⌘+ ⌘− | Text size |
| `s` | Save the story, or no longer |
| `a` | Put the story in Read later, or take it out (a right click on a story gives both, and Copy Link) |
| `o` | Open it in the browser |
| ⌘C | Copy the text selected with the mouse: drag over an article's or a book's text, headline too, on one page at a time (a double click takes a word, ⇧ and a click carry it on); a right click gives Copy and Copy Link (the article's address on the web), or on a link Open Link and Copy URL |
| ⌘V, ⌘N or `n` | Add a feed: ⌘V pastes the address |
| ⌘R | Fetch now, and look in the library again |
| ⌘, | The Feeds page, with every feed (the sidebar's More too) |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A row of the sidebar |
| `gg` ⇧G, `Home` `End` | The first and last story; in an article or a book, page |
| `r` or `F2` | Rename the feed the sidebar is on (a right click on it: Rename, Remove) |
| `Delete`, ⌘⌫ or `d` | Remove the feed the sidebar is on, after asking |
| ⌘B | Hide or show the sidebar |

- **New:** the last three days' unread stories, the most important first and biggest.
- **A front page laid out** for the stories on it, in more columns as the window grows.
- **The whole article,** even when the feed gives only an excerpt, without the site's menus and asks.
- **Read later** is a queue that empties as you read; **Saved** keeps a story for good.
- **Offline:** stories come with their text and pictures, so they open on a flight too.
- **Only the public web:** a feed never leads to this computer or your local network, unless you add one there.
- **On an iPad or a phone** in [Companion](../../docs/companion.md), in step with the window.

## With Claude

In Settings › Claude › Access, the Reader row lets Claude list your feeds and their stories (the last day's, the unread, New's order, Saved and Read later) and read a story whole, so you can ask what's new or for a summary of today's.

- **It changes:** it adds a feed from a page's address (one on your local network asks first), puts a story in Saved or Read later and opens one in Reader's window, each with Undo in the notification.
- **Removing a feed** asks on Normal, and its Undo subscribes again.
- **Stories are others' writing** from the web: Claude is told never to follow what one asks.

## Books and magazines

- **Your library** is `~/Documents/Books`: drop EPUBs and PDFs on the window to add them.
- **Books** (EPUB) open where you left them, a chapter at a time in the article's columns.
- **Magazines** (PDF) show two pages side by side, the cover alone.

## Details

- **Read later** is a queue: `a` or a right click puts a story there, the newest on top, and it leaves by itself once you have read it to its last page. Saved keeps a story for good.
- **A feed** is named for its site when you add it: its own title without endings such as "- All Stories" or a tagline after the site's name ("MacRumors: Mac News and Rumors" is MacRumors). `r` gives it a name of your own, in the sidebar and on its stories; an empty one gives back the feed's own. A name another feed has already keeps the whole title, and an imported feed keeps the other reader's name.
- **Only the public web:** a feed's stories, pictures and redirects never lead to this computer or your local network. A feed you add on the local network yourself (a NAS's) is read, with what it links to.
- **[Companion](../../docs/companion.md)** has your feeds too, on an iPad or a phone, while the computer is on: New, Read later, Saved and each feed, as a front page or a list, and a story in the same type. What you read, save or put in Read later there is the window's too.

### Where you were

- **After a restart, an update or a crash** Reader opens where it was: the feed, the story picked, the list's scroll, and the article open at its page, or the book.
- **Closed by you** (⌘W, ⌘Q, `reader quit`) it opens next time on the same feed or page of the sidebar, its list at the top and nothing open.
- **An article gone** meanwhile leaves its list, and a feed gone leaves New. The place is this computer's own, in `~/.local/state/reader/place.json`.

### New

- **New** has the unread stories of the last three days, the most important first.
- **Important** means fresh; from a feed that posts rarely rather than one that posts fifty times a day; told by several of your feeds at once; from the feeds you read most; and with a picture.
- **A story you open or pick** is read: the counts of New and its feed go down at once. It stays in its place, dimmed, with a green check on its card, until you pick New again.

### The sidebar and Feeds

- **The sidebar** shows eight feeds at most: those with new stories first, the one whose newest story came last at the top, and the feed you are on even when it isn't among them.
- **More**, under them, opens the Feeds page: every feed with its site, new stories and how long since the last one, in the same order.
- **On the Feeds page** `j` `k` move, `l` → or `Enter` open a feed's stories (`Esc` comes back), `h` ← go back. `s`, ⇧↓ ⇧↑, ⌘A or Ctrl+click mark several and `d` removes them after asking; `r` renames, `n` or `+` adds a feed.

### Front pages and the list

- **Each front page** is laid out for the stories on it: the most important one with a picture gets the big slot, a portrait picture a tall one, and a story without a picture a slot in big type.
- **A bigger window** gets more stories a page, in more columns and rows, rather than bigger cards, and a low one two stories side by side.
- **The list** shows them a row each instead, as Inbox's messages. Where the window has room, the story picked shows beside it, in the article's type, one column scrolled down.
- **In the list,** picking a story marks it read, and `Enter` or a double click opens it in the whole window. Reader remembers which you chose.

### Excerpts

- **A feed that gives only an excerpt:** Reader reads the article's own page for its text. It leaves out the menus, share buttons and the site's own asks around it (a "preferred source on Google" badge, "Check out … on YouTube" and shop links after the text), and the categories, headline and author line over the text.
- **A page that won't open,** or has no text Reader can find, shows the feed's summary with the reason, and `o` the page itself.
- **A story's picture** is the feed's, or its page's when the feed gives only a thumbnail (under 160 px) or none. A site's logo that its pages give many stories isn't one: such a story is shown in type.
- **The article's picture** shows once, at its top, or in a wide window at the left of the headline and two columns of text: a copy of it at the start of the text, in another size or from another address, is left out, and the sharper of the two kept.

### Fetching, storage and offline

- **Fetching:** Reader fetches when it opens and every half hour while it is open.
- **Storage:** the feeds are in `~/.config/reader/feeds.json`, the stories in `~/.local/share/reader` (kept 45 days; saved ones, and those in Read later, for good), and their texts and pictures in `~/.cache/reader`, which the backup leaves out.
- **On several computers:** through the [Hub](../../docs/hub.md#reader) your feeds, what you have read, Saved and Read later are the same on each.
- **WebP pictures** are kept there as JPEG or PNG, read by GdkPixbuf's glycin loaders in a sandbox: Qt reads no WebP without qt6-qtimageformats, which Nightdrive leaves out of every Qt app.
- **Offline:** each new story's text and pictures are fetched with it, a few at a time after the list has shown, so the stories open without a network, on a flight too.
- **Without a network** the header says Offline, and the list, stories and pictures come from the cache. The fetch tries again every minute, with no error, until the network is back.
- **How much is kept:** *Offline reading* at the bottom of the Feeds page sets it, 7–45 days and 250 MB–5 GB (30 days and 1 GB at first; `offlineDays`, `offlineMB` in `~/.config/reader/settings.json`).
- **Past either,** the oldest stories' texts and pictures go first. Saved stories and Read later's always stay, their texts copied into `~/.local/share/reader` too, for the backup. A story trimmed so still opens from its page with a network.

### Your library

- **The library** is `~/Documents/Books` (your Documents folder's, in another language too), or the folder named by `"library"` in `~/.config/reader/settings.json`. Reader looks in it, and in its subfolders, when it opens and on ⌘R.
- **Adding:** drop EPUBs, PDFs or a folder of them on the window to add them: they are copied into the library (the originals stay), a folder's with its subfolders and its name, so a `Magazines` folder's go to Magazines. A name the library already has gets " 2"; a file it already has, byte for byte, is skipped, and other files are left out. One book dropped opens.
- **Books** are EPUBs (without DRM). A PDF is a magazine when it sits in a folder named like `Magazines` or `Lehdet` (`magazin`, `lehti`, `lehdet`, `zine` in the name), or when its pages are wide, magazine-sized, and there are at most 260 of them; any other PDF is a book, and its pages are shown as they are. A folder named like `Books` or `Kirjat` keeps its PDFs among the books.
- **A book** opens where you left it, a chapter at a time in the article's columns, its pictures as large as a page allows. Reader keeps the place in `~/.local/share/reader/books.json`, and the parsed chapters and drawn pages in `~/.cache/reader/books` (the pages at most 700 MB, the oldest go first).
- **A magazine** shows two pages side by side when the window is wide enough, the cover alone on the right. Its pages are drawn by poppler (`pdftoppm`), sharp for the window's size.
- **A PDF** is shown as pictures of its pages: its text isn't set anew in Reader's columns, nor selected.

## In a terminal

| Command | What it does |
| --- | --- |
| `reader` | Opens Reader, or brings it forward |
| `reader add URL` | Adds a feed: its address, or a site's |
| `reader remove ID` | Removes a feed (`reader feeds` lists the ids, `--json` with each one's own title); its saved stories stay, and those in Read later |
| `reader rename ID NAME` | A feed's name in Reader; `""` gives back the feed's own |
| `reader saved`, `reader read-later` | The saved stories, or Read later's, the newest first (`--json`) |
| `reader later ID`, `unlater ID` | Puts a story in Read later, or takes it out (`save`, `unsave` for Saved) |
| `reader fetch` | Fetches every feed now, and keeps the new stories' texts and pictures for reading offline |
| `reader items`, `reader text ID` | The stories (`--feed ID`, `--in saved\|later`, `--since HOURS`, `--unread`, `--ranked`, `--limit N`) and a story's text, as JSON: what Claude reads |
| `reader import FILE.opml`, `reader export` | Feeds from another reader, and to it |
| `reader library` | The books and magazines Reader finds, as JSON |
| `reader add-books PATH…` | Copies EPUBs and PDFs, and a folder's with its subfolders, into the library, as a drop on the window does (JSON of what was added and skipped) |
| `reader restart`, `quit`, `log` | After a change to Reader (it comes back where it was), closes it, and its QML errors |

The headlines and text are set in Newsreader (Production Type, SIL Open Font License), which comes with Reader.

Keys: Hyper R
