# Agent notes

The config is **live**: `link.sh` symlinks `config/*` into `~/.config`, and Quickshell and Hyprland reload on save. Keep every
save valid, then check:
- Hyprland: `hyprctl configerrors` should be empty.
- Quickshell: `qs log | tail` should show no QML errors.
- Scripts: `bash -n` for shell, `ast.parse` for Python.
- CI (`.github/workflows/ci.yml`) runs these on every push and pull request, with shellcheck, `nightdrive plugin
  check` (in a throwaway home too), a secret scan and the unit tests (every `*_test.py`, each as `python3 -I` with a
  throwaway home and no desktop variables): `.github/ci/check.py [--secrets]` runs the same locally (`dnf install ShellCheck gitleaks`; `--tests-only`,
  `--no-tests`, `--test FILE…`). CI runs the tests in shares (`--shard N/OF`): dealt out by the times in `.github/ci/times.txt`; one nearing 8 minutes on more than one run (a machine may just be slow) needs them made anew (`shares.py`); 19 shares is the most that run at once. A test that needs a missing tool skips itself with the reason (`skipUnless`); one that can't pass in
  CI goes in `SKIP` in `.github/ci/tests.py` with its reason. A new test's packages go in `.github/ci/packages.txt`, which ci.yml and CI's container here both install.
  A shellcheck warning not in its baseline fails it: fix it, or add a `# shellcheck disable=SCxxxx` with the reason. A
  made-up key in a test goes in `.gitleaks.toml`'s list of them (a test file isn't skipped); another harmless line ends in `gitleaks:allow (why)`,
  before it is pushed; one already pushed has its fingerprint in `.gitleaksignore` (landing changes a commit's id).
- In CI a failed test file runs once more by itself (#6211): one that passes then is *unsteady*, named on the run's summary page
  (`summary.py`; also in the `check` job's log), and the run stays green unless that test is new or changed since the last green run. Whoever
  reads the run makes each unsteady one a bug (`tasks_add`) and looks for the fault in the product first, as it often was there;
  `.github/ci/history.py [--runs N]` lists how often each test has failed and whether the same code passed.
- `verify` runs the new and changed tests 5 times each in CI's container on one core (`.github/ci/container.py`, #6213):
  one that fails even once there would be red or unsteady in CI, so fix it before landing. `--rounds 0` on the way, never for the last verify.
- Which files each test opens is listed by CI on Thursdays (strace, `.github/ci/opened.py`, #6212), or by hand after a big
  move of files: `gh workflow run ci.yml --ref dev -f opened=true`. `verify` picks tests by it, beside its rules by name.
- No test reaches the user's signal bus, where a signal sets off their rules (#3816). Run a test only through
  `check.py --test FILE`, never as `python3 FILE`: by hand it has the desktop's `XDG_RUNTIME_DIR`, and so the bus.
  Checking that it fails on the old code too (in a worktree of HEAD): unsetting `DBUS_SESSION_BUS_ADDRESS` isn't enough,
  as `DISPLAY` autolaunches D-Bus, and a test's `secret-tool` asked the user for a keyring password (#4751). A sender finds the bus only through `$XDG_RUNTIME_DIR` (or `signals emit`), never a `/run/user/UID` fallback, and
  sends nothing without it; a new one goes in `.github/ci/bus_isolation_test.py`, which fails until it is listed there.
- No test reaches the user's files, disks, session or processes (#6177: one emptied the trash of their network drive):
  `check.py` and `verify` run each in a file system of its own (`.github/ci/guard.py`, bwrap), where only `/tmp`,
  `/var/tmp`, `/dev/shm` and the throwaway home can be written, the checkout is read only and `/run/media`, `/mnt`, network
  drives and the buses aren't there. No bwrap, no tests. By hand (`python3 FILE`) nothing holds. One that mounts a FUSE
  drive of its own is listed in `FUSE` there. testwin has a guard of its own (`testwin_guard.py`).
- A test waits for a state, never for a time that is likely enough: `until` in `config/quickshell/kit/waituntil.py` (an
  app's keys: `appkeys.App.until`), whose ceiling is for a hang, as CI is ten times slower. A test found unsteady takes it
  in place of a wait of its own (#6214).
- A test on a real IRC network (Chat) is seen by real people: prefer `testnet.py`'s Ergo and soju. One that needs a real
  network joins only a made-up channel checked empty first, with a throwaway nick, and sends nothing to real channels or
  people (#5224; `plugins/chat/backend/README.md` › Testing).

A Tasks run works in a worktree of its own instead (`plugins/tasks/README.md`), which isn't live until it lands: try it
with Try on the task's page (an app's second window, a terminal, the sandbox), and run nothing from it that acts on the
live desktop (`link.sh`, `nightdrive restart`).

To check a change, run `bin/nightdrive verify` from its checkout first: the size guard, syntax and shellcheck, secrets in
the branch's commits, the tests of the changed files, the plugin and sandbox checks where they apply, a load of each app
whose QML changed (offscreen, its QML errors with file and line), and the shots asked for (`--shot NAME[=IPC…]`, `--win NAME=CMD`), printing only the findings and the pictures' paths (`--help`). The commands
below are for what it doesn't do.
An app over its load budget (`budget:` in verify, `bench_budget_test.py` in CI) should load less at start; `nightdrive
bench ITEM` times it to its first frame (docs/commands.md).
Its `review:` line says whether a new agent reviews the diff before the branch lands: past ~100 lines of code, or a risky
path. Judge a risk its paths don't tell yourself (a delete, a send, a permission in an ordinary file): then it is needed
too. How, and the reviewer's prompt: [`REVIEW.md`](REVIEW.md).

Test over IPC (`qs ipc show`, e.g. `qs ipc call launcher openLevel settings`) and take screenshots with `grim`. `launcher rows`
returns the open level's title, footer and rows as JSON: compare it before and after a change to the launcher.
The user may be typing on this same desktop, and the launcher and menus take the keyboard: run `~/.local/bin/nightdrive
agent-warn "the launcher"` before opening one (once per burst of tests) and open it only after it returns (~5 s countdown
with sound). Use the full path: an agent's shell may not have `~/.local/bin` in its PATH, and if the command fails, don't
open anything.
A test window (an app's test instance, a terminal, a preview for a screenshot) never opens on the user's desktop: open it
with `nightdrive testwin [--size W[xH]] [--shot FILE] -- CMD` (`--keep`, then `testwin shot NAME FILE` and `close NAME`),
which puts it on a headless screen out of sight and takes its picture there (widths 1400, 720, 560, 420), or in the
sandbox. It runs in a throwaway home with the desk's look and none of the user's data, bus, keyring, Hub, Claude, MIDI devices or sound
(#5044, #5294): give it data with `--fill DIR` (made up, laid out as a home) or `--copy PATH` (the user's own, copied), and
call its IPC with `testwin ipc NAME call …`. A demo video: `testwin record NAME FILE.mp4` (its window opened with `--gpu`), keys and IPC, `testwin record stop NAME` (#5763), never the desktop. A browser goes there too with a throwaway profile (`--user-data-dir=/tmp/…`, never one the user has open: that window opens on the desk, #5747). Never `--real-home` on your own: opening an app there changes the user's data. Its timers and animations run there as on the desk (`testwin check`): a save or step that doesn't come is the
app's. Keys go to it with `testwin keys NAME KEY…` (`j`, `Return`, `ctrl+s`), not Hyprland's `send_shortcut`, which a
Qt window out of focus ignores (#4160): our apps' windows (each has an `AppTestKeys {}`) get them with no focus moved
(#4266), any other program's takes the keyboard for the moment; exit 3 means a key of the user's came meanwhile. The exceptions are a window the user is meant to see (Try, a demo they asked for): started from your shell, not
through `hyprctl dispatch exec`, it opens as a tile without the keyboard, never in a tab group (`config/hypr/agent-windows.lua`
knows it by `CLAUDECODE=1`); it needs no agent-warn, but say it opened, as the user has to click it.
`tasks search`, `task`, `window`, `new`, `project`, `do` and `open` move the user's Tasks window: from your shell (`CLAUDECODE=1`) they don't (#4445), `search` prints its matches and the others refuse; `--window` only when the user asks.
Don't press Enter over IPC on rows that act on real things (Home Assistant devices, Power).
On a machine without Hyprland, or to leave the user's desktop alone, use the headless container: `nightdrive sandbox
check` (exit 1 with the findings) and `nightdrive sandbox shot NAME`, `ipc …` for the rest (docs/sandbox.md; no agent-warn there).
A program that stays for the session is `daemon("NAME", cmd)` in `config/hypr/autostart.lua` (a plugin's: `p.daemon` in its `hyprland.lua`), never a
plain `hl.exec_cmd`: `hypr/scripts/daemon` runs it as `nightdrive-daemon-NAME.service`, which brings it back after a crash (`daemons_test.py` holds to it).
A new or changed service (a unit, such a program): `nightdrive sandbox crash` kills them all and says which come back (~1.5 min).
Each checkout has its own sandbox; a session that needs one apart from others in the same checkout adds `--name ID` to every
command, and ends with `--name ID down`. `nightdrive sandbox list` shows them all: remove only your own.
On an Apple Silicon Mac these tools (testwin, sandbox, games check, verify) queue for the GPU by themselves (#5967,
docs/sandbox.md › The GPU's turn): no `flock` around them, nor inside `gpu run` (it would wait for itself); a wait says whom it is for (`nightdrive gpu`), so give the command
time rather than starting it again. Close a `--keep` window once done, as it holds its turn. Any other program heavy on the GPU (a game, a
WebEngine page) runs under `nightdrive gpu run -- CMD`. Three sandboxes at most, on an M5 often one (its GPU has
32 queues for all windows, #6360: remove yours once done); after a GPU timeout nothing starts (exit
5): stop and tell the user, never work around it.

**Pitfalls**
- Menu icons are invisible private-use glyphs in strings. Don't retype those lines, and compare the glyph counts with HEAD.
  (The top bar uses icon names instead: `config/topbar/scripts/icon`.)
- `pkill -f foo` matches its own shell: use `'[f]oo'`.
- A new file that `link.sh` links (a unit, a command) isn't on this machine until `link.sh` runs: `nightdrive update` runs
  it for users, but a commit in this tree doesn't. Run `./link.sh` after adding one (#3313's unit missed it, #3364).
- Hyprland's config is Lua: `hyprctl dispatch 'hl.dsp.…'`.
- To bring a window up, `hyprctl dispatch 'NIGHTDRIVE_RAISE("address:0x…")'` (`hypr/window-raise.lua`), never a bare `hl.dsp.focus`:
  that leaves a floating window under the others. `window_raise_test.py` holds to it.
- Quickshell reloads once the files under `config/quickshell` have been quiet for a second (`kit/AppReload.qml`, #6088), so
  wait ~3 s before looking. It doesn't reload for a plugin's menu: restart it to test a change there with
  `~/.local/bin/nightdrive restart`, never `qs kill; setsid -f qs`: it runs under a supervisor that starts
  it again after a crash, and a `qs` started by hand has none. To stop it, `qs kill --any-display` (plain `qs kill` may
  miss it and leave two bars). And never put `qs kill` in backticks in text that passes through a shell: it runs.

**Branches**
- `main` is stable: stable-channel users get it with `nightdrive update`. Every change is made in `dev`, a fix to what
  users run too, and reaches `main` only in a release, once tested. Users pick their channel with `nightdrive channel`
  (stable or dev).
- Check the branch before committing (`git branch --show-current`): it is `dev`, or `task/N` in a Tasks run's
  worktree, which lands in `dev` when the user presses Land ("Land in dev") on the task in Tasks' Needs you; the run
  asks nothing about it (#4066). No commits straight to `main` and no
  cherry-picks, so `main` is always an earlier point of `dev` and a release has nothing to conflict with.
- A release, and pushing, are the user's decisions: don't do either unasked. How a release is made (`nightdrive
  release`, its notes and picture): `RELEASING.md`, read by the session that makes one.
- A big piece of work that shouldn't hold up or swell the next release (a new app: Calendar, Contacts) gets a branch of
  its own off `dev`, in a worktree beside the live one: `git worktree add ~/dotfiles-<name> -b <name> dev`. `~/dotfiles`
  stays on `dev`, so the desktop doesn't change; an app runs from the worktree (`qs -p ~/dotfiles-<name>/plugins/<name>/app`)
  or in the sandbox (the worktree's own `bin/nightdrive sandbox` runs a container of its own for it, once the branch has `dev`'s sandbox script). A request about what users already have (Mail, Deck, the desktop) goes to `~/dotfiles`, the new
  thing's to its worktree. The apps' kit (`config/quickshell/kit`) changes only in `dev`, merged into the branch from
  there (`git merge dev`, often). The branch is merged into `dev` once it is usable, and reaches users in the release after.
- A part of an app that works without Nightdrive (Deck's player and CLI) has a repo of its own in `~/Projects`; the
  Nightdrive window over it stays here, with the kit.

**Conventions**
- English comments that explain *why*.
- Read a big file in parts: `grep -n` first, then the range you need (`sed -n`, Read with offset). Whole only the
  files you edit, never several at once just to look around: each read stays in the session's context.
- Code is written only by Claude, so files stay small for the context: one file does one thing, ~200–400 lines. Past ~600,
  split off what stands on its own (a component, a library, a level); past ~800 it must be split (generated files such as
  `Icons.qml` excepted). A new app or feature is planned in small files from the start.
  `config/hypr/scripts/size-guard [REPO]` holds the line (here, Deck, Ferry; `sandbox check` runs it): a file over 800
  may not grow and none may cross it. Upstream code we only build (doubletake) isn't ours to split and isn't guarded.
  Opt-in as a commit hook: `size-guard --install [REPO]`. When growth is justified, say why with a `Size-guard: <reason>`
  line in the commit message; exceptions are its `EXEMPT` list.
- Colours come from `Theme.*` in QML, and the bar's from `TopBar.c()` (bar-style; source: `THEMES` in `hypr/scripts/theme`).
- Machine-specific values are named constants at the top of each file.
- A setting users would want the same on every machine (docs/sync.md's table) lives in the shared settings,
  `~/.config/nightdrive/settings/<area>.json`, read and written only through `config/hypr/scripts/ndsettings.py`
  (Python imports it, shell runs it, QML uses `NdSettings.qml`), not a file of its own in `~/.local/state`. Moving an
  old one in: its entry in `LEGACY` there (#3358).
- Nothing personal goes in the repo. Private additions use the git-ignored *local* slots (docs/make-it-yours.md).

**Documentation**
- The README, `docs/*.md`, each plugin's `README.md` and the `SHORTCUTS.md` files are the documentation, and the website
  (nightdrive.sh: Documentation, Plugins) is built from them, not written separately. So a change users can see updates
  them in the same commit: a new feature, key, command or option gets its line there.
- Keep it short: its readers know computers, and a long README goes unread. Say what isn't self-evident (keys, commands,
  limits, what the user must do) and leave out what the UI already shows, but never what matters.
- The README is the introduction a new reader gets through in a few minutes: an item there is at most ~60 words (what it
  gives the user, and a link), and the details go to the topic's page in `docs/` or the plugin's README, under headings of
  their own and in short items. A new command goes in `docs/commands.md`, a change to the bottom bar in `docs/sessions.md`.
- A new `##` / `###` section in the README or a new file in `docs/` also needs a place in the website's contents
  (`data/docs.json` in the nightdrive-website repo). Its build (`tools/build.sh`) lists what has none and stops.
- A push to `main` rebuilds the website's pages by itself (`.github/workflows/website.yml`; the site's README explains
  it), but that build stops on such a missing place too: check `tools/build.sh --ref dev` there before a release.

**Done**: a new app or feature is planned with [`CHECKLIST.md`](CHECKLIST.md), its plan saying which of its questions
apply (a launcher row, Settings, keys, Claude's tools, `--json`, signals, Hub, Companion, docs, tests …), and is finished
when each of those is answered. Its release line, when users will see it: a `- [ ] ` line at the end of the release's
task in Nightdrive Tasks (now #5656, "Nightdrive: seuraava julkaisu"), added with `tasks_edit` `note_append` (English, at
most 250 characters, its task number and commit at the end). Only add it: don't read that task, to save context; only
the release-notes work reads them all. After a release the task is done and a new "Nightdrive: seuraava julkaisu" takes
its place (no version: patch or minor is picked when releasing), with its number here.
A new look or motion that is hard to agree on in words gets a web demo in `docs/demos` first, drawn on the desk's kit
there and opened with `nightdrive demo NAME` (`docs/demos/README.md`); the PM asks the user whether a task needs one.

**Recipes**
- *App* (one of Nightdrive's own, a window: Mail, Deck): a plugin folder whose `app/shell.qml` is a Quickshell config of
  its own, built from the apps' kit (`config/quickshell/kit/README.md`: sidebar, page header with its `AppHeaderButton`s, rows, buttons, panels, key sheet), started from `config/quickshell/kit-example`, with the keys every app shares from `kit/AppKeys.qml` (`kit/SharedKeys.js`: j k, h l, s x c v, d, r, n …; a key of its own over one of them only by an exception there; its key sheet takes them with
  `Shared.line`, and `kit/sharedkeys_test.py` lists it in `APPS`). A
  change to a kit part reaches every app: compare each app's screenshots before and after. Its command in `bin/` (one,
  named for the app) is built on `kit/app.sh`.
- *Plugin* (an optional feature: a bar icon and menu, keys, a service): a folder `plugins/<id>/` as `plugins/README.md`
  explains (copy its Disk example, or `plugins/localsend`), then `nightdrive plugin check <id>`. After changing its
  `module.jsonc` or adding a menu or launcher levels (`<Name>Levels.qml`), run `nightdrive plugins installed`; after
  changing its keys, `hyprctl reload`.
- *Ferry* is an app of its own (github.com/nightdrive-sh/ferry): its server, `ferry` command and window change in its
  repo, against its `docs/protocol.md`. `plugins/ferry` is only Nightdrive's side: the top bar module and menu, which
  use `ferry list --json` and the other commands, the hook Ferry runs when its box changes (`~/.config/ferry/hook`), and
  `install.sh`, which installs Ferry's latest release without its tray icon (`nightdrive update` runs it with
  `--update`). `FERRY_FROM=<a Ferry checkout's linux/>` installs one that isn't released.
- *Bar icon and menu* in the core (on every desktop): an entry in `topbar/modules.jsonc` (its place in the bar), a case
  in `topbar/scripts/status` (`emit ICON TEXT CLASS`), and `quickshell/<Name>Menu.qml` (copy an existing menu). Size it
  with `nightdrive topbar adjust`. Every menu follows the rules in `plugins/README.md` › The menu: `MenuHeader` first, rows
  `MenuRow`, section titles `MenuSection`, hint and error lines `MenuNote`, colours `Theme.*`.
- *Launcher level:* a page or group of pages goes in its own `quickshell/<Name>Levels.qml` (copy `BehaviourLevels.qml`:
  `levels`, `titles`, `parents`, `items`, `activate`, `footer`, `entered`; optional keys: `extCtrl`, `extDelete`, `extMove` there),
  listed in `qmldir` and in `exts` in `Launcher.qml`; the row that opens it goes in `rootItems`/`statics` there. Give a row whose name changes an `id` or `key`: `LauncherRows.qml` keeps the selection on it through every change by that, so a level does nothing about the selection itself (#6380).
- *Settings page* (Settings' window, `config/settings`): its rows (name, icon, search words) in `pages/<id>.json`, what they
  show and change in `<Name>Page.qml` (the kinds of control: `SettingsPage.qml`: a switch, a choice, a slider, a text or
  password to write, a value to copy, a page whose rows act, open further or are removed, a command in a terminal …), listed in `Moved.qml`; a
  removal, or an act that can't be undone, asks first (`remove`, `ask`). The reading and
  writing go in a part of `config/quickshell/prefs/`, which the launcher's level uses too: never a second copy.
- *Keybinding:* `hypr/bindings.lua`, and the same entry in `hypr/SHORTCUTS.md` (the launcher reads that file). An app opens
  with Hyper + a letter (`"MOD3 + X"`, `Hyper X` in SHORTCUTS.md); desktop features use ⌘⇧ / ⌘⌥; ⌘ + a letter is the apps'.
- *Command:* a subcommand in the case at the bottom of `bin/nightdrive` (link.sh links it to `~/.local/bin`), its code in
  a file of `bin/nightdrive.d/` (sourced by it) or a script of its own.
