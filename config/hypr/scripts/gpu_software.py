"""Whether a test window is drawn on the processor (Mesa's llvmpipe) instead of the GPU (#6370).

An M5's GPU has 32 queues for the whole machine and a window holds one until it closes (gpu_queues.py). An app of ours
drawn by llvmpipe takes none, nor a turn on the GPU, so it doesn't wait behind a game either. Measured on 30.12.2026 with
25 of our apps at 1400x900: 0 queues instead of 1, the first frame 20-90 ms later, 0-2.6 s more processor time in all, and
the same picture but for the smoothing of a curve's edge. What it can't do is move: a window that is all animation drew
6-11 frames a second instead of 30, so a video needs the GPU (testwin --gpu).

Only our apps (Quickshell, OpenGL): a GTK 4 program draws with Vulkan, which ENV doesn't reach, and would take the GPU
without a turn. Not one with a web view, which is heavy, and only where the queues run out.
"""
import gpu_queues
import gpu_turn

ENV = {"LIBGL_ALWAYS_SOFTWARE": "1"}


def fits(cmd):
    """Whether cmd is an app of ours that a test window can draw without the GPU, on a machine short of its queues."""
    return bool(gpu_queues.pool() and gpu_turn.apps_in(cmd)) and gpu_turn.weight(cmd) == "light"
