# Accurate Dictation

Dictation (F5, [docs/dictation.md](../../docs/dictation.md)) with half the errors in Finnish: Parakeet hears every dictation and decides its language, English stays Parakeet's, and Finnish goes to OpenAI's Whisper large-v3-turbo on the GPU. A dictation takes about 1.2 s instead of 0.4 s. Everything stays on the computer.

- In a test of 17 dictations mixing Finnish, English and product names, the word error rate fell from 34 % to 15 %, and names right from 20 to 36 of 54.
- Whisper alone hears a Finn's English as Finnish and translates it, which is why Parakeet decides the language.
- When the server is down, dictation goes on with Parakeet alone, a little slower (~1.4 s).
- Installing builds whisper.cpp with Vulkan (a few minutes) and downloads about 4 GB of models. A download that breaks off is tried again a few times; if it still fails, install again and it goes on from where it stopped.
- The models (about 4.5 GB of memory) are loaded only around dictation: pressing the key loads them in about a second while you speak, and they leave memory 30 s after the last dictation.
- Your own names for Whisper to spell right go in `~/.config/voxtype/whisper-prompt`, one line separated by commas (the default lists Nightdrive, Hyprland, Claude …).

## In a terminal

| Command | What it does |
| --- | --- |
| `accurate-dictation status` | Whether it's on, and whether dictation uses it (`--json` for scripts) |
| `nightdrive plugins off accurate-dictation` | Back to Parakeet alone, at once; `on` brings it back |
| `~/.config/hypr/scripts/dictate restart` | Dictation picks up the change without logging out |

Needs: a Vulkan GPU (Apple Silicon with Asahi, or a PC's AMD, Intel or NVIDIA GPU) and Voxtype (docs/dictation.md)
