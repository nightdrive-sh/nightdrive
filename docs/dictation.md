# Dictation (Voxtype)

Hold **F5** or **Fn** on a Mac, **Insert** on a PC (or another key: below), speak, and let go: the text is typed into the active window.
With **Hyper** (Caps Lock) or **⌘⌥** held too, it goes to [Ask Claude](claude.md) instead: its field opens at once and
listens, and what you said is sent when you let go, the answer coming in its card.

In one of Nightdrive's apps with no text field in use, the words go to the app's own field and wait there for Enter:
in Tasks, the open task's Claude (when it has a session), else the project's Project Manager on show. The same goes
for [Companion](companion.md)'s Dictate.

Dictated in the middle of a sentence (after a word or a comma), the words get a leading space and a lower-case first
letter, except "I", acronyms and names the English dictionary knows (a Finnish name is lowered). That needs the text
before the cursor, which Wayland doesn't give: it works in Nightdrive's apps (Tasks, Mail, Notes, Text, Story,
Calendar, Contacts) and in GTK apps. In browsers, Electron and Qt apps and terminals the words are typed as heard.

It runs fully offline with [Voxtype](https://github.com/peteonrails/voxtype) and NVIDIA's Parakeet model, on the CPU (about 1.4 s for 6 s of speech on an M2 Max).

Voxtype is installed by hand:

1. Download the binaries for your machine from the [Voxtype releases](https://github.com/peteonrails/voxtype/releases)
   (version 1.1.0) into `~/.local/bin`, check their sha256 (`SHA256SUMS.txt`) and drop the version and platform from the
   names: `voxtype-onnx` (Parakeet), plus `voxtype-audio-bridge`, which gives the recording card its sound level
   (the card itself is Nightdrive's, below the top bar; Voxtype's own is turned off).
   - PC: the `linux-x86_64` files, `onnx-avx2` for `voxtype-onnx` (`onnx-avx512` if `grep avx512f /proc/cpuinfo` finds it).
   - Apple Silicon Mac: the `linux-aarch64` files.
2. Download the model (into `~/.local/share/voxtype/models`). Parakeet picks the language itself and can't be told
   which: the int8 model keeps short Finnish words in Finnish, the full one (`parakeet-tdt-0.6b-v3`) often writes them
   in Cyrillic ("testi" → "Тесты."), so the daemon no longer uses it, even when it's installed.

```sh
voxtype-onnx setup --download --model parakeet-tdt-0.6b-v3-int8
```

3. `sudo dnf install wtype` so the text can be typed into windows (without it, it goes to the clipboard).
4. `~/.config/hypr/scripts/dictate restart` starts the daemon now; from then on it starts at login.

The settings are in `config/voxtype/config.toml`, which `link.sh` links into `~/.config/voxtype/`. `hypr/scripts/dictate`
starts the daemon with the best model installed, and handles the keys and the muted-mic check. The mic is the MacBook's
own on a Mac (Asahi and Aurora), whichever is the default one, and the default one elsewhere; with the lid closed, the
next one there (below). On Aurora its name is read when the daemon starts: if dictation listens to another microphone,
`~/.config/hypr/scripts/dictate restart` looks for it again, and without it the default one is used.

Only the microphone that records counts as muted: ⌘F5 mutes the default one, so with a webcam as the default the Mac's
own still hears you. When the one that records is muted, a card says so and nothing is recorded; to unmute the Mac's own,
pick it as the input in the Sound menu and press ⌘F5.

## While you dictate

While the key is held, what plays pauses (Deck, a video in the browser, any player the media keys reach), and after you
let go, what was playing goes on. **Settings › Sound › While you dictate** picks instead **Lower the volume** (this computer's
sound drops to a tenth), **Mute**, or **Keep playing**; `nightdrive dictation media` shows the choice, and
`nightdrive dictation media pause|lower|mute|keep` changes it. Lowering and muting reach only this computer's sound:
Deck playing on a speaker keeps playing then, while a pause stops it there too.

## The lid closed

With the lid closed a laptop's own microphone hears nothing, so dictation takes the first of these that is there:

1. Nightdrive's iOS app, open in front on an iPad or iPhone ([Companion](companion.md)): the card names the device
   instead of showing the level.
2. Bluetooth headphones (AirPods). In music mode they have no microphone: the first dictation switches them to headset
   mode, which takes a second or two (a card says so), and they go back to music mode 30 s after the last one.
3. A display's or webcam's microphone.
4. A USB microphone.

The card names the microphone beside the level. When none is there, it says "No microphone hears you: lid closed" as
soon as you press the key, and nothing is recorded. **Settings › Sound › Microphones with the lid closed** turns each off or on
(Enter) and changes the order (⌥↑ ⌥↓; in the Launcher's Sound › Dictation Ctrl+↑/↓); `nightdrive dictation` shows the same (`--json`), and `nightdrive dictation order
bluetooth usb`, `on`/`off KIND` change it (kinds: `companion`, `bluetooth`, `display`, `usb`).

## Accurate dictation

The [Accurate Dictation](../plugins/accurate-dictation/README.md) plugin halves the errors in Finnish: Parakeet (the
full model) hears each dictation and decides its language, and Finnish goes to Whisper large-v3-turbo on the GPU (about
1.2 s a dictation instead of 0.4 s). It needs a Vulkan GPU: without one, dictation stays Parakeet alone.

    nightdrive plugins install accurate-dictation  # or Launcher › System › Install › Plugins

Its installer (`plugins/accurate-dictation/install.sh`) does this, and each step can be run by hand on another machine:

1. `sudo dnf install cmake gcc-c++ git vulkan-headers vulkan-loader-devel spirv-headers-devel glslc vulkan-tools`, then
   check that `vulkaninfo --summary` lists a `PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU` or `_DISCRETE_GPU` (llvmpipe, Mesa's software
   Vulkan, is the CPU: Whisper takes ~24 s a dictation there).
2. `plugins/accurate-dictation/build-whisper.sh` builds whisper.cpp's `whisper-server` with `-DGGML_VULKAN=ON` from a
   pinned tag into `~/.local/share/nightdrive/whisper.cpp` (Fedora's `whisper-cpp` package has neither Vulkan nor the
   server).
3. The models `parakeet-tdt-0.6b-v3` and `large-v3-turbo` into `~/.local/share/voxtype/models` (`voxtype-onnx -c
   /tmp/x.toml setup --download --model …`: a throwaway config, as `setup` writes the model into the one it's given).
4. A venv at `~/.local/share/nightdrive/dictation/venv` with `onnx-asr`, `onnxruntime` and `numpy`
   (`plugins/accurate-dictation/venv.sh` has the versions). When they don't support Fedora's Python yet (3.15 in Fedora
   45), it is made with an older one, installed with dnf (`python3.14`).
5. `systemctl --user enable --now plugins/accurate-dictation/systemd/nightdrive-accurate-dictation.service` (it starts
   `nightdrive-whisper-server.service` too), then `~/.config/hypr/scripts/dictate restart`.

While the plugin is on, `dictate daemon` gives Voxtype's Whisper engine the plugin's `whisper-cli`, which sends each
recording to the server, and transcribes it with the int8 Parakeet itself when the server doesn't answer. The models
(~4.5 GB of memory) are loaded only around dictation: `dictate start` starts the server, which loads them in ~1 s while
you speak, and it exits 30 s after the last dictation (`IDLE_SECS` in `lib/server.py`).

## Your own corrections

An executable `~/.config/voxtype/post-process` (not in the repo) gets each dictation on stdin before it's typed and returns
the text to type on stdout, e.g. a script that puts product names right (Hyperland → Hyprland). Voxtype's own
`[text] replacements` match whole words only, so an inflected form slips past them. It's picked up at the next login.
It has 2 seconds; when it fails or returns nothing, the text is typed as heard.

Each dictation sends `dictation.done` on the signal bus ([Signals](signals.md)) with how many characters and words it had,
never the words.

## A key on a PC

A MacBook's F5 sends the mic key (`XF86AudioMicMute`), and Fn reaches the system. A PC keyboard usually has neither,
so there Insert is the key (Shift+Insert still pastes); a mic key that sends `XF86AudioMicMute` works as F5. Where Insert
is awkward (a laptop's Fn layer), give dictation another key in `config/hypr/local.lua`, held like F5:

```lua
hl.bind("Pause", hl.dsp.exec_cmd(os.getenv("HOME") .. "/.config/hypr/scripts/dictate start"), { locked = true })
hl.bind("Pause", hl.dsp.exec_cmd(os.getenv("HOME") .. "/.config/hypr/scripts/dictate stop"), { locked = true, release = true, transparent = true, ignore_mods = true })
hl.bind("SUPER + ALT + Pause", hl.dsp.exec_cmd(os.getenv("HOME") .. "/.config/hypr/scripts/dictate claude-start"), { locked = true })
```

(`transparent` keeps the release working when you click with the mouse while holding the key, `ignore_mods` when ⌘⌥
is still held; the third line dictates to Ask Claude.)

`hyprctl reload` isn't needed: Hyprland reloads on save. Things that got in the way on a Keychron K8:

- **A mic or assistant key** often sends a shortcut as one tap (Win+C, Cortana's), so the release comes at once and
  holding it does nothing. Turn it into a free key with keyd (`[alt]` or `[meta]` layer, e.g. `c = f18`, in a file of its
  own under `/etc/keyd/` with the keyboard's id in `[ids]`) and bind that key to `voxtype-onnx record toggle`: one press
  starts, the next one stops. The **Copilot key** of newer laptops is often such a tap too (⇧⌘F23, `SUPER + SHIFT + F23`).
- **F20** is `XF86AudioMicMute` in XKB, the hold-to-talk key above: a tap of it starts and stops at once. F13–F18 are
  free (XKB names them `XF86Tools`, `XF86Launch5` … `XF86Launch9`).
- With **keyd** running (the Mac Keyboard Shortcuts plugin), the right Ctrl arrives as the left one, so it can't be bound
  on its own.
- `sudo keyd monitor` shows what a key sends.

Timings for 6 s of speech on the CPU: Parakeet 1.4 s, Whisper small 4.3 s, medium 13.7 s, large-v3-turbo 24 s.
Whisper with `language = ["fi", "en"]` gets Finnish right but takes 48 s for a 3 s word on an M2 Max's CPU.
