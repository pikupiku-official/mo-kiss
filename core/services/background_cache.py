"""Resolve offline-graded images once, when the game indexes assets."""
import os


def graded_path(root, original):
    relative = os.path.relpath(original, os.path.join(root, "images"))
    cached = os.path.join(root, "outputs", "backgrounds-480", relative + ".png")
    try:
        if os.path.getmtime(cached) >= os.path.getmtime(original):
            return cached
    except OSError:
        pass
    return original
