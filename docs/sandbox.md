# Nightdrive in a headless container (`nightdrive sandbox`)

`nightdrive sandbox` runs the desktop in a rootless Podman container with no screen. Use it to check a change and take a
screenshot of it on a machine without Hyprland (a build server, say), or without taking over the keyboard of the desktop
you're sitting at.

- Needs Linux with rootless Podman and a GPU render node (`/dev/dri/renderD*`, readable by you): without one Hyprland crashes at start.
- Tested on x86_64 (Rocky Linux 9, Intel GPU; Fedora 44, NVIDIA RTX 4070 SUPER) and aarch64 (Fedora Asahi Remix 44 on a 14" MacBook Pro, M2 Max; Aurora Fedora Remix 45 on a 16" one, M5 Max).
- With NVIDIA's own driver the container gets the host's NVIDIA libraries (`config/sandbox/gpu`), as they must match the kernel's module. With another GPU beside it, the sandbox uses that one.
- With Aurora's driver (`drm_aurora`) it gets the host's Aurora Mesa, as Fedora's in the image doesn't know that GPU. The host's Fedora may be newer than the image's: if its Mesa one day doesn't load there, `--fedora N` with the host's version does.
- Not on macOS, where Podman runs in a VM without a GPU.

The first `up` builds the image (~10 min, ~4.5 GB: KWin brings much of KDE), then starts it:

    nightdrive sandbox up
    nightdrive sandbox check        # exit 1 and the findings: Hyprland's config, Quickshell, plugin check, size guard
    nightdrive sandbox crash        # kills every service and says which come back (below)
    nightdrive sandbox soak         # hours of sleeps, restarts and cut networks, and a report of what broke (below)
    nightdrive sandbox shot NAME    # prints the path of NAME.png (in ~/.cache/nightdrive/sandbox/shots)
    nightdrive sandbox ipc launcher openLevel settings
    nightdrive sandbox exec hyprctl clients
    nightdrive sandbox vnc          # wayvnc on the tailnet address, for watching and clicking; `vnc stop` ends it
    nightdrive sandbox down
    nightdrive sandbox list         # every sandbox container, its checkout, VNC port and memory (--json too)

`check`, `shot`, `ipc` and `exec` start the sandbox first if it isn't up. `check` runs, with the repo's paths in its output:

- `Hyprland --verify-config` and `hyprctl configerrors`
- Quickshell's log since its last reload: a failed reload (`ERROR`) or a QML runtime error (`WARN … @File.qml[line:col]: …`)
- `nightdrive plugin check` on the plugins
- the size guard on the repo (`config/hypr/scripts/size-guard`, AGENTS.md › Conventions)

`crash [--json] [--keep]` tests what happens when a service crashes (`config/sandbox/crash`), in about a minute and a half:

- It takes a container of its own, with a systemd and a login session in it (the sandbox itself has neither), and removes it after (`--keep` leaves it up). Yours stays as it is.
- It kills (SIGKILL) every unit in `config/systemd/user` and `plugins/*/systemd` that runs all the time, the session's programs (`daemon(…)` in `config/hypr/autostart.lua`), what they run under them (Quickshell), and Claude's MCP server.
- It kills the desktop's Quickshell three times in all: each of its own helpers (`udevadm`, `wl-paste`) has to run once after that, or it is a `FAIL`. One that lasts is started with `setpriv --pdeathsig TERM`, which ends it with the shell.
- `ok`: back within its `RestartSec` and 10 s, and its state or its work as before (a sensor's signal comes, the bus has its states and its listeners, a lost one named, a task added meanwhile reaches the Hub).
- `skip`: not tested, as it doesn't run in the container (what only starts in a VM, dictation).
- `gap`: what a killed one leaves running.
- `FAIL`: a service or program that stays down, comes back late or without its state, or that nothing starts again before the next login. Any makes the exit code 1.
- A service whose program or device the container lacks runs `sleep` in its place (`unit only`): its unit is tested, not the program. A new service is found by itself; when it can't run there, `FAIL` says so, and it gets what it needs in `probes.py` or a line in `units.py`'s `STAND_IN`.

### The soak

`nightdrive sandbox soak [--hours N]` (6 hours unless told) looks for what breaks only with time (`config/sandbox/soak`). It
starts in the background and goes on when the terminal closes. This computer doesn't sleep and stays online: all of it
happens in a container of its own.

    nightdrive sandbox soak --once      # one short cycle of each kind, some minutes
    nightdrive sandbox soak status      # how far it is, and its report's path
    nightdrive sandbox soak stop        # ends it and removes its container

- `sleep`: logind's suspend with all that hangs on it. The container is frozen for 5–75 s where a computer would stop, and the lock has to be up after it, and open. Every other time the network is away until 5 s after the wake.
- `network`: cut for 5–40 s while work goes on (a task added has to reach the Hub after), or four short cuts in a row.
- `restart`: `nightdrive restart`, two of them at once, every service at once, or Hyprland's reload.
- `stall`: five services at a time stopped where they are (SIGSTOP), one after another: the desktop has to answer meanwhile, and they have to go on after it.
- `oneshot`: the timers' programs (backup, Hub sync, tasks due …) killed midway: the next run has to succeed.

After each cycle every service has to run and do its work as in `crash`, the desktop has to answer, and every JSON file of
Nightdrive's has to be whole. What broke is a finding, and the cycles go on.

- The report is `~/.local/state/nightdrive/soak/<start>/report.md`, written anew as it goes, so one cut off still says what broke, when, in which cycle, with the log's lines; also which program grew. `events.jsonl` beside it has everything.
- It runs a copy of the checkout as it was at the start, uncommitted changes too: what lands meanwhile doesn't get in.
- Each cycle takes its own light [turn on the GPU](#the-gpus-turn), and waits for the load. Between them, asleep, and while it waits, the container is frozen and has no turn.
- It ends by itself on a GPU timeout, on battery power (`--on-battery` allows half an hour), under 20 GB of free disk or 2.5 GB of memory, and when its container is removed. `soak --wait` stays until the end: exit 1 when something broke, 2 when it ended early.
- A frozen container's clocks run on, as a sleeping computer's monotonic one doesn't, so a timeout may end sooner here than after a real sleep. Drivers and Wi-Fi's own reconnecting aren't tested.

### The boot splash

`config/sandbox/splash-vm` boots the splash (`config/splash`) in a virtual machine with an encrypted disk, types its
password and takes pictures, as a mistake there would show only at the next boot, before the disk is open. It needs KVM
and QEMU; `--help` lists the steps.

    config/sandbox/splash-vm build /tmp/splash
    config/sandbox/splash-vm run /tmp/splash prompt screen wait:4 shot:asked type:nightdrive key:ret root

### The repo inside

The repo is mounted read-only, so an edit reloads in the sandbox as on the desktop: once the files have been quiet for a
second. A plugin's menu needs a restart there too.

The container gets its own `config/hypr/local.lua` and `xdph.conf` mounted over the repo's, and an empty `local.d` over
yours, so your own `local.lua` and `local.d` don't apply there.

### What it has

The container matches a MacBook Pro 14" as far as Hyprland goes, not the hardware: battery, Bluetooth, Wi-Fi and sound
stay empty. None of the optional parts (`plugins.txt`, `plugins/`) is installed, so the desktop is the one you get with
`install.sh --none`.

To see a part's rows, bar module and keys, fake its installed test:

    nightdrive sandbox exec sh -c 'printf "#!/bin/sh\n" > ~/.local/bin/deck && chmod +x ~/.local/bin/deck && nightdrive plugins installed'

A test that asks systemd works too, as there's no user manager to start anything (LocalSend):

    nightdrive sandbox exec sh -c 'systemctl --user enable nightdrive-localsend.service && nightdrive plugins installed'

A plugin folder put in the container's `~/.local/share/nightdrive/plugins/` is picked up like one of the repo's, which is
handy for trying one out.

### One app's window: `nightdrive testwin`

For a window of an app, not the desktop itself, there is a lighter way on a running Nightdrive:

    nightdrive testwin [--size W[xH]] [--scale S] [--shot FILE] -- CMD

- It opens what CMD starts on a headless screen far off the desk, at that size and without the keyboard, takes its picture with `--shot` and closes it.
- The screen is made once and kept, the sessions' windows side by side on it (one waits while it's full), so the desk's screens don't change with each test.
- `testwin record NAME FILE.mp4` films a kept window (30 pictures a second, no sound; on an M5 Mac one opened with `--gpu`) until `testwin record stop NAME`, or for `--seconds N`: a demo video without your desktop in it. FILE is there once the video is whole; closing the window ends it too, and half an hour is the longest.
- `--keep` leaves the window open: then `testwin shot NAME FILE`, `ipc NAME call …`, `close NAME`, `list`.
- Every window of what CMD starts goes there, a browser's too (`-- brave-origin --user-data-dir=/tmp/profile`). A window or layer that comes or moves to your screen instead (a layer that names no screen, full screen on another one) closes with its program, and the next shot or keys exits 1 saying so.
- CMD must stay as long as its window (no `setsid -f`): what it started ends with it. It gets Wayland only, no X server.
- It can't hold a program that hands over to one you already run (a browser given a profile that is open, `--real-home` with Ghostty): that window opens where the running one is.
- `testwin check` says whether Qt's timers, animations and keys work on such a screen as on the desk (exit 1 if not).
- While the session is locked (the login screen after a start too) no window is drawn there: a shot, a recording, keys and check exit 4 saying so.
- A picture all of one colour (a window not drawn yet) gets a warning, and `"blank"` in `--json`.

#### Keys

`testwin keys NAME KEY…` types into a kept window (`j`, `Return`, `ctrl+s`, `shift+Tab`: xkb key names).

- A window of Nightdrive's apps gets them with no focus moved (the kit's `AppTestKeys`), so the window you are in never blinks inactive.
- A Qt app reads keys only in its active window, so any other program's test window has the keyboard for that moment, once you aren't typing, and gives it back (exit 3 if a key of yours came meanwhile).
- A key is named as it is unshifted on the layout: a name xkb doesn't know (`?`) or one the layout has only shifted (`question` on a Finnish one: send `shift+plus`) exits 2 before any key is sent.
- A window closed before its keys exits 1.

A layer (layer-shell surface) of the program never keeps your keyboard, which Hyprland gives a layer on any screen. An
on-demand one gives it straight back; an exclusive one is closed with its program, and the next shot or keys exits 1
saying so. Ask for none under testwin (`NIGHTDRIVE_TESTWIN` is set), as Files' Quick Look does: its keys then go to the
app's window.

#### A throwaway home

Whatever CMD is (an app, a terminal), it runs in a throwaway home, gone once the window is closed, so opening and killing
it changes nothing of yours.

- It gets copies of the theme, the shared settings, the region and GTK's settings, your fonts and icons, and the commands you have installed, from the checkout testwin is in.
- It has none of your data, signal or session bus, keyring, sound card, MIDI devices (ALSA has no configuration there), Hub or Claude.
- Your disks are empty folders there (`/run/media`, `/mnt`, network drives), your home can be read but not written, except the checkout testwin is in, and no process of yours can be ended. The disks in Files' sidebar are the computer's: don't mount or unmount one.
- A variable that leads into your home is dropped: give a test's own in CMD (`-- env NOTES_DIR=… qs -p …`).

Data for a picture:

- `--fill DIR`: made-up data, DIR laid out as a home (`DIR/.local/share/nightdrive/inbox/…`)
- `--copy PATH`: a file or folder of yours, copied to the same place (repeatable). The Hub's address, Claude's login and ssh keys are never copied, and `claude` and `ssh` refuse to run there. A full path inside copied data still leads to your file, which can't be saved there.
- `--real-home`: your real files and session, which the app may change or lose

### `nightdrive verify`

`nightdrive verify` runs `sandbox check` and the shots for a change together with the repo's other checks: size guard,
syntax, the changed files' tests, and a load of each changed app (offscreen, or here when it has a layer-shell window). It
prints only the findings and the pictures' paths; its `--help` says the rest. Besides the tests that name a changed file it
runs the 40 nearest of those that open one, by a list CI makes each Thursday (fetched with `gh`, if you are logged in), and
says how many are left to CI.

The new and changed tests run five times each in CI's own container besides (Podman: Fedora 44, root, UTC), on one core, as a
test that passes on a fast desktop may fail there. The first run of a week builds its image (~1 min, 2.3 GB). It has no GPU,
so it takes no turn on it and isn't one of the three sandboxes; on an Apple Silicon Mac two such containers run at once, and
the next waits for its place, 45 minutes at most. It ends after 15 minutes, saying which rounds weren't run. Tests that skip
themselves there (it has no Chromium) are named with the reason.
`--rounds 0` leaves it out, and `.github/ci/container.py FILE…` runs only it. It doesn't cover x86_64 on an arm64 machine.

For example:

    nightdrive verify --shot 'settings=launcher openLevel settings' --win 'tasks=qs -p plugins/tasks/app'

`--win-fill` and `--win-copy` give testwin's data.

## One per checkout

Each checkout has a sandbox of its own, so sessions working in different worktrees don't queue on one container or take
over each other's.

- The main checkout's is `nightdrive-sandbox`, as before; a worktree's is named after its folder without the `dotfiles-` prefix: `~/dotfiles-ask` runs `nightdrive-sandbox-ask`.
- Each has its own folder for screenshots and logs (`~/.cache/nightdrive/sandbox-ask/shots`) and its own VNC port, the first free one from 5901 up (`list` and `vnc` show it).
- Two sessions in one checkout share its sandbox (its keys and open launcher too). One that needs its own picks a name: `nightdrive sandbox --name 2069 up`, and the same `--name 2069` on each command after it (or `NIGHTDRIVE_SANDBOX=2069`).
- On another Fedora than 44: `nightdrive sandbox --name f45 --fedora 45 up`, in an image of its own (or `NIGHTDRIVE_SANDBOX_FEDORA=45`); the commands after it need only the name, and it stays on that Fedora until an `up` with another. RPMs that aren't in the COPR yet come from a folder with `createrepo_c`'s metadata: `NIGHTDRIVE_SANDBOX_RPMS=DIR`, before the COPR's.

`up` won't remove a container of its name that runs another checkout (an older shared one, or two worktrees with the same
folder name elsewhere), and `down` removes only this checkout's: `--name ID down` removes that one whatever it runs.
`down --all` removes every container started from this checkout, those with a `--name` too.
Before a container goes (`up` replaces one too), its apps, then Hyprland, then KWin are asked to end, which takes a second or
two, so nothing is killed in the middle of its work on the GPU.
`list` marks a container whose checkout is gone, e.g. a removed worktree: remove it with `--name ID down`.

A Tasks run's sandboxes go by themselves (its worktree's, those with a `--name` too): as its turn ends (and any
command it left in the background), when its branch lands and with its worktree. As a turn ends they stay up while the
task waits for you and while Try's terminal is open. The next command that
needs one starts it again.

### Memory, inotify and the image

- A sandbox takes about 1 GB of memory and some of your inotify instances (`fs.inotify.max_user_instances`, 1024 after `nightdrive update`): when those run out, a new sandbox's Hyprland starts with no output.
- `up` warns when memory or instances run short and says how many other sandboxes are up.
- The image is shared: it is tagged with a hash of the Containerfile and the package lists, so checkouts with the same ones use one image, and a branch that changes them builds its own beside it instead of over it.
- `nightdrive sandbox prune` removes the images no container uses, except the newest and this checkout's own.

## The GPU's turn

On an Apple Silicon Mac a GPU that hangs takes the desktop with it, and many programs drawing at once have hung it. So
`testwin`, `sandbox up` and `crash`, `games check` and `verify` wait for a turn there by themselves, in one queue, and say
whom they wait for. On other computers nothing changes.

- **Heavy**, alone: a game, a browser, an app with a web map. `testwin` knows these; `--heavy` says it of another program.
- **Light**, two at once: an app of ours in a test window, a sandbox starting, `verify`'s sandbox check and shots.
- A window left open with `--keep` keeps its turn until it is closed, so close it when done.
- No turn: `verify`'s tests, on this machine and in CI's container, as neither is given the GPU, and its app loads offscreen, which don't open it.
- On an M5 a test window of our own apps takes none either, nor any of the GPU's queues: the processor draws it (Mesa's
  llvmpipe). The picture is the same but for a curve's edge here and there, a start costs 0–3 s more processor time, and
  animations run at 6–11 pictures a second. So a video (`testwin record`) needs a window opened with `--gpu`, which takes a
  light turn. Apps with a web map, other programs, `bench` and `testwin check` stay on the GPU.
- `sandbox crash`, `sandbox soak`, `games check` and `verify`'s tests also wait while the load is over the number of cores.
- After half an hour without a turn they give up. Exit code 5 (`verify` lists it as a finding).
- Three sandboxes are up at most. A fourth isn't started: `up` names the one idle the longest and how to remove it (exit 2).
- On an M5 the GPU has 32 queues in all: a window takes one until it is closed, and the one that gets none stays empty.
  So 6 stay free for the desktop and your own windows: a turn waits, and a sandbox isn't started, when it would leave
  fewer. A sandbox counts as 7, so on a normal desktop there is room for one at a time: remove yours once done.
  `nightdrive gpu` shows how many are taken. Work in a sandbox that is up never waits for them.
- Once the kernel's log has a GPU timeout (Asahi's or Aurora's words for one), none of them starts until the Mac is restarted.

`nightdrive gpu` shows who has the turn and who waits (`--json`). A script of your own takes one with
`nightdrive gpu run [--light] [--load] -- CMD`; without `--light` it is heavy, `--load` waits for the load too. `CMD` finds
`NIGHTDRIVE_GPU_TURN` set. A turn ends with the program that has it, however that ends. `--in-sandbox` is for work in a
sandbox that is up, which needs no more of the GPU's queues.

A heavy `CMD` that has used no GPU time in 5 minutes is stopped when someone waits for its turn, with all it started, and
the log says so. One that hasn't opened the GPU yet isn't judged, nor any on Asahi's driver, which doesn't tell the time.

`nightdrive gpu log [N]` prints the last turns (20, or `N`; `--json`): who had each, how long, and how it ended: an exit
code, a signal and who sent it, or killed without a word. After a GPU timeout it also says who had the turn then, who
waited, which turns had just ended, and which programs outside the queue had the GPU open. The kernel doesn't say which
of them hung it. The log is on this machine alone, in `~/.local/state/nightdrive/gpu-turns.jsonl`. A script that locks
`/tmp/cold-start-gpu.lock` by hand (`flock`, as Cold Start's older ones do) is waited for but gets no line there: only a
timeout's record names it.

## Display and VNC

The display sizes are constants at the top of `config/sandbox/sandbox`. Screenshots are taken at 3024x1964, scale 2 (the
MacBook Pro 14"). `vnc` drops it to 1512x982 at scale 1, the same UI size with a quarter of the pixels, which a viewer over
the tailnet keeps up with; `vnc size WxH [SCALE]` sets it to a viewer's window (in pixels, at its screen's scale), and
`vnc stop` sets it back.

- VNC is published only on the host's tailnet address (`tailscale ip -4`, read when the sandbox starts) on port 5901 (a further sandbox the next free one).
- It signs in with user `nd` and a password that `vnc` prints (new with each `up`).
- It is encrypted with RSA-AES or TLS, which the viewer must support: TigerVNC 1.13 or later does.
- TLS uses your own certificate, kept in `~/.local/share/nightdrive/sandbox-vnc` for every sandbox. A viewer told to trust it (`vncviewer -SecurityTypes=X509Plain -X509CA=<it> ADDRESS`) checks the server without asking, where RSA-AES asks to accept the key each time.
- The host's firewall must let the port in from the tailnet; `vnc` prints the firewalld command.
- A viewer can't resize the display (TigerVNC: turn off "Resize remote session"); `vnc size` does.

Try on a task's page (Tasks) does all this: TigerVNC opens signed in and trusting the certificate, the display follows
its window at your screen's scale while Try's terminal is open, the menu or launcher level the change is in is open,
and the keyboard isn't grabbed in full screen.

## How it runs

Hyprland 0.56 / aquamarine 0.14 can't run on the headless backend alone ("no allocator available"), and needs a host
compositor with xdg_wm_base v6 and wl_compositor v6: sway 1.11 and Weston 15 are too old. KWin 6.7's virtual backend
(`kwin_wayland --virtual`) works, so Hyprland runs nested in it (Wayland backend, output `WAYLAND-1`), started with
`start-hyprland` as the login screen does. `config/sandbox/inside` does the work inside the container.

- `kwin_wayland` has `cap_sys_nice` as a file capability, which a rootless container can't exec: the image removes it
  (`setcap -r`). `--cap-add SYS_NICE` would work for KWin but puts the cap in the ambient set, and then bwrap refuses to run,
  which breaks glycin (gdk-pixbuf's JPEG loader, i.e. swaybg's wallpaper).
- `kwin_wayland --no-lockscreen`: KWin locks the screen after 5 idle minutes and hides the Hyprland window. Hyprland then gets
  no frame callbacks and stops drawing: VNC freezes on the last frame and grim hangs.
- `podman run --init`: `sleep infinity` as PID 1 doesn't reap, and the top bar's scripts pile up as zombies.
- `QT_QPA_PLATFORM="wayland;xcb"` in the commands' environment, as hyprland.lua sets it: `qs log` and `qs ipc` only find
  instances with the same display connection.
- `cursor.no_hardware_cursors` in the container's `local.lua`: KWin would draw the cursor outside Hyprland's frames, so moving
  it wouldn't update the VNC image. wayvnc runs with `-r` (the cursor drawn into the image): Remmina showed none without it.
- wayvnc is 0.10 from Nightdrive's COPR, as VNC Display's: Hyprland fails a cursor capture frame when the cursor changes
  shape, e.g. on a click, and Fedora 44's 0.9.1 then exits, dropping the viewer. 0.10 only logs it.
- A file mounted inside the read-only repo needs a file to mount over, and Podman would create a missing one in the repo
  itself, owned by a subordinate uid. `up` makes an empty `local.lua` / `xdph.conf` instead when the repo has none, and
  `down` removes them again (only if still empty). They are git-ignored.
- The image is tagged (and labelled) with a hash of the Containerfile and the package lists; `up` builds it when no image
  has that hash, and tags one built under another tag (the old `:latest`) instead of building it again.
  `nightdrive sandbox build` rebuilds it by hand, always with the newest packages of Nightdrive's COPR. The hash doesn't
  know their versions, so `up` says when the image is behind the COPR (a new Quickshell, say).
