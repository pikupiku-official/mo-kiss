"""Preview published 1999 backgrounds through the game's asset and RCA code."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    sys.path.insert(0, str(ROOT))

import pygame

from core import config
from core.runtime.composite import Composite
from core.services.image_manager import ImageManager
from dialogue.background_manager import draw_background


def preview(keys):
    masters = ROOT / "images" / "BG_1999"
    published = ROOT / "images" / "BG_1999_480p"
    output = ROOT / "outputs" / "bg1999" / "previews"
    output.mkdir(parents=True, exist_ok=True)
    available = {file.stem for file in masters.glob("*.png")}
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    manager = ImageManager()
    try:
        stage = pygame.Surface((config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT), depth=32)
        manager.scan_image_paths(*stage.get_size())
        for key in keys or sorted(available):
            if key not in available:
                raise ValueError(f"Unknown 1999 background key: {key}")
            path = published / f"{key}.png"
            if manager.image_paths["bg"].get(key) != str(path):
                raise RuntimeError(f"Game did not select {path}")
            image = manager.get_image("bg", key)
            if image is None or image.get_width() > 640 or image.get_height() > 480:
                raise RuntimeError(f"Invalid 480p image: {path}")
            draw_background({
                "screen": stage, "image_manager": manager,
                "background_state": {"current_bg": key, "zoom": 1, "pos": (0, 0)},
            })
            frame = pygame.transform.scale(stage, (640, 480))
            if image.get_size() == frame.get_size() and (
                pygame.image.tobytes(frame, "RGB") != pygame.image.tobytes(image, "RGB")
            ):
                raise RuntimeError(f"Background changed before RCA: {key}")
            for level in (3, 4):
                result = frame.copy()
                Composite(level).apply(result)
                target = output / f"{key}-rca{level}.png"
                pygame.image.save(result, target)
                print(target.relative_to(ROOT))
    finally:
        manager.cleanup()
        pygame.display.quit()


if __name__ == "__main__":
    preview(sys.argv[1:])
