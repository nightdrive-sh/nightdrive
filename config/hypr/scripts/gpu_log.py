"""What the kernel says of a GPU that has stopped (#5968), for the sensor that follows it (signals/sensors/graphics.py)
and for the doctor (doctor/check_desktop.py).

Asahi's driver writes "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler, things will probably break"
100 s after a job began that never ended. Its "** GPU timeout" isn't looked for by those two: the GPU recovers from that one (#5958:
four of them, and it worked on for six minutes). Neither says alone that the desktop is stuck: Hyprland must also not
answer. Other drivers reset the GPU and have words of their own: not looked for.

Aurora's (#6126) are drm_aurora, and on the M4 and M5 a module that is called aurora. They give a command up after a few seconds and
say so: "drm_aurora 582600000.gpu: watchdog gave up on a render command of asid 44 …", "aurora: … compute publication
of owner 18 gave up after 30000 ms". The program whose command it was loses the GPU ("GPU work of a client failed"),
the others go on, unless the firmware went with it: "Aurora GPU firmware crashed; aborting in-flight fences", "… GPU
unusable until reboot", or a recovery that itself timed out (those from drm_aurora.ko's own strings, 7.4.0-aurora26, #6194).
"""
AURORA = r"^(?:drm_)?aurora:? .*"
TIMED_OUT = (r"^asahi .*Job timed out on the DRM scheduler|"
             + AURORA + r"(?:Job timed out on the DRM scheduler|watchdog gave up on a|publication of owner \d+ gave up after|"
                       r"GPU firmware crashed|GPU unusable until reboot|recovery phase \d+ timeout|GPU recovery timed out)")
# -k: this boot's kernel lines alone, which only the kernel and root can write
SAID = ["journalctl", "-k", "-q", "-o", "cat", "-n", "1", "-g", TIMED_OUT]

# Either of them, for the turns on the GPU (gpu_turn.py, #5967): one it recovered from came minutes before the hang on
# 25.12.2026, so nothing more is started on it after that either
FAILED = TIMED_OUT + r"|^asahi .*GPU timeout|" + AURORA + r"(?:GPU timeout|GPU work of a client failed)"
FAILED_SAID = [*SAID[:-1], FAILED]
# Each of those as it comes, with its time, first the last ten minutes' (gpu_timeout.py)
FOLLOW_FAILED = ["journalctl", "-k", "-q", "-o", "json", "--output-fields=MESSAGE", "-f", "--no-tail", "--since=-600s", "-g", FAILED]


def follow(since_s):
    """The command that prints each such line as it comes, first those of the last since_s seconds."""
    return ["journalctl", "-k", "-q", "-o", "cat", "-f", "--no-tail", f"--since=-{int(since_s)}s", "-g", TIMED_OUT]


def since(at):
    """The command that prints the driver's lines from the Unix time `at` on."""
    return ["journalctl", "-k", "-q", "-o", "cat", f"--since=@{at:.0f}", "-g", "^(asahi|(drm_)?aurora:?) "]
