"""Export transparent poses for the local background comparison."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame
from core.services.image_manager import ImageManager
from dialogue.character_manager import _build_character_snapshot


def export():
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    manager = ImageManager()
    try:
        manager.scan_image_paths(1440, 1080)
        state = {"image_manager": manager}
        output = ROOT / "outputs/bg1999/detail"
        output.mkdir(parents=True, exist_ok=True)
        # E001, two-person shot.
        poses = {
            "momoko": ("MMK_T00_ARM03_CLO01", "MMK_F00_EYE06_00", "MMK_F00_MOU00_00",
                       "MMK_F00_BRO01_00", "MMK_F00_CHE00_00"),
            "masuda": ("MST_T00_ARM_0006", "MST_F00_EYE_0001", "MST_F00_MOU_0001",
                       "MST_F00_BRO_0004", ""),
        }
        for name, (torso, eye, mouth, brow, cheek) in poses.items():
            parts = dict(eye=eye, mouth=mouth, brow=brow, cheek=cheek)
            image, _ = _build_character_snapshot(state, name, torso, parts, (0, 0), 2.3)
            width = round(image.get_width() * 480 / 1080)
            height = round(image.get_height() * 480 / 1080)
            pose = pygame.transform.smoothscale(image, (width, height))
            pygame.image.save(pose, output / (name + ".png"))
    finally:
        manager.cleanup()
        pygame.display.quit()


if __name__ == "__main__":
    export()

