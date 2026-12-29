"""Render before/after backgrounds at their actual E000 and E001 positions."""
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "bg1999" / "e000-e001"
SHOTS = {
    "E000": {"ベルリンの壁崩壊", "ベルリンの壁破壊", "berline wall demolished", "ベルリンの壁1999"},
    "E001": {"車窓⑥", "車窓⑦", "混んでいる国分寺駅改札内", "通学路②"},
}


def shots():
    for event, keys in SHOTS.items():
        remaining = keys.copy()
        script = (ROOT / "events" / f"{event}.ks").read_text(encoding="utf-8-sig")
        for line in script.splitlines():
            if not line.lstrip().startswith("[bg_show "):
                continue
            args = dict(re.findall(r'(\w+)="([^"]*)"', line))
            name = args.get("storage")
            if name in remaining:
                remaining.remove(name)
                yield name, [float(args[key]) for key in ("bg_x", "bg_y", "bg_zoom")]
        if remaining:
            raise ValueError(f"{event} missing backgrounds: {remaining}")


def main():
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    sys.path.insert(0, str(ROOT))
    import pygame
    from core import config
    from core.runtime.composite import Composite
    from core.services.background_cache import graded_path
    from core.services.image_manager import ImageManager
    from dialogue.background_manager import draw_background, show_background

    OUT.mkdir(parents=True, exist_ok=True)
    originals = {p.stem: p for p in (ROOT / "images" / "BG").iterdir() if p.is_file()}
    # The KS key predates the selection of the DSCN3811 camera angle.
    originals["混んでいる国分寺駅改札内"] = ROOT / "demo/bg1999/gate/3811/original-wide.png"
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    screen = pygame.Surface((config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT), depth=32)
    try:
        for label in ("before", "after"):
            manager = ImageManager()
            try:
                manager.scan_image_paths(*screen.get_size())
                for name, placement in shots():
                    published = ROOT / "images" / "BG_1999_480p" / f"{name}.png"
                    if manager.image_paths["bg"].get(name) != str(published):
                        raise RuntimeError(f"Game did not select {published}")
                    if label == "before":
                        photo = originals[name]
                        manager.image_paths["bg"][name] = (
                            graded_path(str(ROOT), str(photo))
                            if photo.parent == ROOT / "images" / "BG" else str(photo)
                        )
                    if manager.get_image("bg", name) is None:
                        raise ValueError(f"Cannot load {name}")
                    state = {"screen": screen, "image_manager": manager, "background_state": {}}
                    show_background(state, name, *placement)
                    draw_background(state)
                    frame = pygame.transform.scale(screen, (640, 480))
                    for level in (3, 4):
                        result = frame.copy()
                        Composite(level).apply(result)
                        pygame.image.save(result, OUT / f"{name}-{label}-{level}.png")
            finally:
                manager.cleanup()
    finally:
        pygame.display.quit()


if __name__ == "__main__":
    main()
