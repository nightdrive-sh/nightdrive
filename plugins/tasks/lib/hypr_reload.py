#!/usr/bin/env python3
"""Hyprland reloaded after a landing or an unlanding changed its config in the live checkout (#4166).

Git rewrites a changed file by removing the old one and writing a new one. Hyprland's own reload on save can fall
in that gap: it reports "cannot open ~/.config/hypr/hyprland.lua" and, once the file is back, doesn't reload again,
so the new config (a new require) stays out until `hyprctl reload`. So after the checkout has moved, with every file
in place, Tasks reloads it itself when a file Hyprland reads changed: a .lua of config/hypr/ or of a plugin's folder
(its hyprland.lua, bindings.lua). Only for the checkout ~/.config/hypr links to, and only inside a Hyprland session:
another repo, or a checkout that isn't the desktop's, leaves Hyprland alone."""

import os
import subprocess
from pathlib import Path

CONFIG = ".config/hypr/hyprland.lua"   # linked into the live checkout by link.sh


def live(top):
    """The checkout Hyprland's config comes from is top"""
    link = Path(os.environ.get("HOME", "~")).expanduser() / CONFIG
    try:
        return link.resolve().is_relative_to(Path(top).resolve() / "config/hypr")
    except OSError:
        return False


def changed(top, before, after):
    """The files that differ between the two commits, as paths in the repo (signals_reload.py's too)"""
    out = subprocess.run(["git", "-C", str(top), "diff", "--name-only", "--no-renames", before, after], check=True,
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL).stdout
    return out.splitlines()


def hypr_files(top, before, after):
    """The files between the two commits that Hyprland reads"""
    return [f for f in changed(top, before, after)
            if f.endswith(".lua") and (f.startswith("config/hypr/") or f.startswith("plugins/"))]


def after(top, before, after_):
    """Reloads Hyprland when the move from before to after_ in top changed its config: True when it did"""
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or before == after_ or not live(top):
        return False
    try:
        if not hypr_files(top, before, after_):
            return False
        return subprocess.run(["hyprctl", "reload"], capture_output=True, timeout=15,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError, ValueError):
        return False    # the landing stands: a reload by hand (hyprctl reload) does the rest
