# Accurate Dictation

Dictation (F5, [docs/dictation.md](../../docs/dictation.md)) with half the errors in Finnish: Parakeet hears every dictation and decides its language, English stays Parakeet's, and Finnish goes to OpenAI's Whisper large-v3-turbo on the GPU. A dictation takes about 1.2 s instead of 0.4 s. Everything stays on the computer.

- In a test of 17 dictations mixing Finnish, English and product names, the word error rate fell from 34 % to 15 %, and names right from 20 to 36 of 54.
- Whisper alone hears a Finn's English as Finnish and translates it, which is why Parakeet decides the language.
- When the server is down, dictation goes on with Parakeet alone, a little slower (~1.4 s).
- Installing builds whisper.cpp with Vulkan (a few minutes) and downloads about 4 GB of models.
- The models (about 4.5 GB of memory) are loaded only around dictation: pressing the key loads them in about a second while you speak, and they leave memory 30 s after the last dictation. Logging in loads nothing.
- Your own names for Whisper to spell right go in `~/.config/voxtype/whisper-prompt`, one line separated by commas (the default lists Nightdrive, Hyprland, Claude …).

## In a terminal

| Command | What it does |
| --- | --- |
| `accurate-dictation status` | Whether it's on, and whether dictation uses it (`--json` for scripts) |
| `nightdrive plugins off accurate-dictation` | Back to Parakeet alone, at once; `on` brings it back |
| `~/.config/hypr/scripts/dictate restart` | Dictation picks up the change without logging out |

## Removing

`nightdrive plugins off accurate-dictation` is enough to stop using it. To get the disk space back (about 2 GB):

```sh
systemctl --user disable --now nightdrive-accurate-dictation.service nightdrive-whisper-server.service
rm -rf ~/.local/share/nightdrive/dictation ~/.local/share/nightdrive/whisper.cpp \
  ~/.local/share/voxtype/models/ggml-large-v3-turbo.bin
~/.config/hypr/scripts/dictate restart
```

The full Parakeet (`~/.local/share/voxtype/models/parakeet-tdt-0.6b-v3`, 2.4 GB more) can go too, unless Voxtype's `config.toml` names it for plain dictation; the int8 one is dictation's own.

## Troubleshooting

- **The models' download fails:** one that breaks off is tried again a few times; if it still fails, install again and it goes on from where it stopped.
- **"Server failed" after a Fedora upgrade:** its new Python left the server without its packages; `nightdrive update` sets them up again, with an older Python (`python3.14`) if they don't support the new one yet.

Needs: a Vulkan GPU (Apple Silicon with Asahi, or a PC's AMD, Intel or NVIDIA GPU) and Voxtype (docs/dictation.md)
