"""What the kernel says of a GPU that has stopped (#5968), for the sensor that follows it (signals/sensors/graphics.py)
and for the doctor (doctor/check_desktop.py).

Asahi's driver writes "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler, things will probably break"
100 s after a job began that never ended. Its "** GPU timeout" isn't looked for by those two: the GPU recovers from that one (#5958:
four of them, and it worked on for six minutes). Neither says alone that the desktop is stuck: Hyprland must also not
answer. Other drivers reset the GPU and have words of their own: not looked for.
"""
TIMED_OUT = r"^asahi .*Job timed out on the DRM scheduler"
# -k: this boot's kernel lines alone, which only the kernel and root can write
SAID = ["journalctl", "-k", "-q", "-o", "cat", "-n", "1", "-g", TIMED_OUT]

# Either of them, for the turns on the GPU (gpu_turn.py, #5967): one it recovered from came minutes before the hang on
# 25.12.2026, so nothing more is started on it after that either
FAILED = TIMED_OUT + r"|^asahi .*GPU timeout"
FAILED_SAID = [*SAID[:-1], FAILED]
# Each of those as it comes, with its time, first the last ten minutes' (gpu_timeout.py)
FOLLOW_FAILED = ["journalctl", "-k", "-q", "-o", "json", "--output-fields=MESSAGE", "-f", "--no-tail", "--since=-600s", "-g", FAILED]


def follow(since_s):
    """The command that prints each such line as it comes, first those of the last since_s seconds."""
    return ["journalctl", "-k", "-q", "-o", "cat", "-f", "--no-tail", f"--since=-{int(since_s)}s", "-g", TIMED_OUT]


def since(at):
    """The command that prints the driver's lines from the Unix time `at` on."""
    return ["journalctl", "-k", "-q", "-o", "cat", f"--since=@{at:.0f}", "-g", "^asahi "]
