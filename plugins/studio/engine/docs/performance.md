# Studio's speed: how it is measured

In a music app the sound comes first: the audio thread has the length of its buffer to render it (5.3 ms for the
256 frames at 48 kHz Studio asks for), and one that takes longer is heard as a click. These measure it, so a change can
be compared with before (#5317).

## The engine

    nightstudio bench [SONG.studio] [--secs N] [--frames 128,256] [--json]

plays the song (without one, the bench song: twelve tracks of every instrument, two SoundFont kits and instruments, 28
effects of every kind) through the live engine's render, a buffer at a time, and prints for each buffer size its time
against the budget (average, 99th percentile, worst), the buffers over it, what the render allocated or waited on
(none is allowed), samples that weren't numbers, and how fast an export renders the song. `--each` gives each track's
time alone, with and without its effects: where the time goes. `--save FILE` writes the bench song.

    nightstudio bench --live [--secs N]

runs the engine as the window does (`serve`) playing the song in real time into the null output (`STUDIO_AUDIO=null`:
no sound, no sound card, no MIDI device opened): its whole process's CPU, its callbacks' times, and what it sends the
window. Its numbers move with the CPU's clock, which a thread that mostly sleeps keeps low: compare runs pinned the same
way (`taskset -c 0-3` for the efficiency cores).

`{"cmd": "stats"}` asks a running engine the same of its real sound card (docs/protocol.md).

## The window

    plugins/studio/bench_window.py [SECS]

opens the bench song in a test window out of sight (`nightdrive testwin`, on the null output), plays it, and measures
its frames (how often it draws, and each one's cost from Qt's render-loop log), its CPU and the messages each way; then
with the track of the most notes picked; then a knob turned 200 steps, as a drag does. The test screen runs at 30 Hz.

## The numbers

A MacBook Pro M2 Max (Asahi Fedora), the bench song. P: pinned to a performance core, E: to an efficiency core.

| | Before (32bd997a) | After |
| --- | --- | --- |
| Engine, 256 frames, avg / worst (budget 5333 µs), P | 366 / 483 µs (6.9 %) | 358 / 461 µs (6.7 %) |
| Engine, 256 frames, avg / worst, E | 1167 / 1561 µs (21.9 %) | 977 / 1360 µs (18.3 %) |
| Engine, 128 frames, avg / worst (budget 2667 µs), E | 579 / 762 µs | 476 / 659 µs |
| Buffers over budget, allocations, waits, NaN | 0, 0, 0, 0 | 0, 0, 0, 0 |
| Export, × real time, P / E | 16.7× / 5.1× | 16.8× / 6.2× |
| Live engine (`--live`, E cores): CPU, callback avg / worst | 54 %, 2.9 / 3.9 ms | 45 %, 2.4 / 3.3 ms |
| Engine → window | `pos` 30/s, 2.4 kB/s | the same |
| Window playing: frames, a frame's sync + render, qs CPU | 30/s, 0.02 ms (worst 2), 5.2 % | 30/s, 0.01 ms (worst 2), 5.4 % |
| Window, track of 128 notes picked | 30/s, 0.03 ms (worst 3), 6.2 % | 30/s, 0.07 ms (worst 5), 6.5 % |
| Window, a knob's step on that track | 4.9 ms, 5.8 kB to the engine | 0.27 ms, 5.8 kB |

What changed: the delay lines' (reverb, chorus, flanger, delay) wrap-around without a division, a track Reverb's combs
read at a distance worked out once a block, and the synth's oscillator steps worked out only while the pitch glides (the
same sound to the bit); the window's edits copy only the track they change, and the track list no longer builds every
row again on each edit (the knob's 4.9 ms, more than a frame at 120 Hz, were mostly those two).
