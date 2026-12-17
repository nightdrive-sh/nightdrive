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
way (`taskset -c 0-3` for the efficiency cores). The null output's thread runs at normal priority unless `STUDIO_RT=1`
(below); `STUDIO_RT=0` keeps a sound card's there too.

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

## Real-time priority and quiet tracks (#5324)

The audio thread asks for real-time priority (SCHED_RR 10, below PipeWire's own 20): straight from the kernel where the
process may (`ulimit -r`), else through rtkit, as PipeWire's threads get theirs (src/rt.rs). `stats` says what it got
(`realtime`). A thread that stops waiting for the sound card (a card gone, a song too heavy for the CPU) is put back at
normal priority after 100 ms of running without a pause (RLIMIT_RTTIME's soft limit), before the kernel's hard limit
would end the engine. Besides keeping a busy process off it, a real-time thread runs the CPU at its full clock (schedutil), so
each callback is over sooner and the core sleeps longer. `bench --live` on the efficiency cores (`taskset -c 0-3`):

| The bench song, live, E cores | Normal priority (`STUDIO_RT=0`) | Real-time (`STUDIO_RT=1`) |
| --- | --- | --- |
| Nothing else running: callback avg / worst, CPU | 2.4 / 3.4 ms, 45 % | 1.0 / 1.6 ms, 19 % |
| Four busy loops on the same cores: avg / worst | 0.94 / 3.6 ms | 0.93 / 1.2 ms |

A track's effects are skipped while its input is silent, once their tails have rung out (to −100 dB, and a second more)
and what they give out is silent too (src/fx_chain.rs): the same sound to the bit, LFOs, a compressor's release and a
bitcrusher's step moved on as if they had run. The bench song plays every track all through, so it is unchanged (361 /
959 µs avg on P / E); two songs made from it show the rest:

| `bench SONG --secs 69`, 256 frames, avg (worst) | Before (e1154d36) | After |
| --- | --- | --- |
| Its notes taken out (Studio open, not playing), P | 179 µs (565) | 42 µs (206) |
| The same, E | 459 µs (570) | 97 µs (511) |
| Each track in one quarter of a 32-bar song, P | 226 µs (359) | 130 µs (272) |
| The same, E | 578 µs (1122) | 333 µs (705) |

The window draws the playhead every frame of the screen while playing, between the engine's `pos` events (30 a second),
where the song is by the pace those events show (app/smoothbeat.js): on a 120 Hz screen it glides rather than step every
fourth frame, for a frame drawn each refresh. A knob's step sends the track without its notes while the engine already
has them (`track` without `notes`, protocol 9). `bench_window.py 6`, on the 30 Hz test screen:

| The window | Before (e1154d36) | After |
| --- | --- | --- |
| Playing: frames, a frame's sync + render, qs CPU | 30/s, 0.01 ms (worst 1), 6.3 % | 30/s, 0.03 ms (worst 2), 7.7 % |
| Track of 128 notes picked | 30/s, 0.07 ms (worst 5), 8.5 % | 30/s, 0.04 ms (worst 3), 9.0 % |
| A knob's step on that track | 0.73 ms, 5844 bytes to the engine | 0.39 ms, 882 bytes |

## A synth's knob turned (#5376)

`bench_window.py 5 --knobs` turns the Bass's Brightness › Rest knob on the synth's page, by a mouse's drag (60 steps a
second) and a MIDI keyboard's knob (100), stopped and playing. While playing a QML Timer ticks once a frame, so the
steps there are the test screen's 30 a second. Both runs back to back on a busy machine (load ~11), so the engine's
times move with the load (it went over its budget playing with nothing turned too):

| Turned | Before (f1fea8ea) | After |
| --- | --- | --- |
| Mouse, stopped: a frame's polish avg (worst), the window's time a step | 8.6 ms (32), 1.2 ms | 2.5 ms (11), 1.5 ms |
| MIDI, stopped: polish avg (worst) | 9.0 ms (24) | 2.9 ms (15) |
| Mouse, playing: polish avg, frame gaps over 50 ms in 5 s | 9.0 ms, 13 | 3.0 ms, 3 |
| Messages to the engine a step (mouse) | 2 (`track` and `midiTarget`) | 1 |
| Engine's callback avg, stopped (mouse / MIDI) | 205 / 182 µs | 158 / 151 µs |

What changed: the sound's picture over the tiles (SoundScope.qml) was drawn again every frame of a turn, its ~1600 calls
of synthrows.js `lane()` taking 7–8 ms of the window's thread; scope.js works out the same points inline, and the
picture is two layers drawn again only when what each reads changes (a Brightness knob redraws only its curve). The
song sends `midiTarget` only when it changes.
