"""Run the game's existing Composite pass at both display scales."""
from pathlib import Path
import sys

import pygame

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from core.runtime.composite import Composite


def render():
    if sys.argv[1:] == ["--resolution"]:
        stems = ["resolution/original", *(f"resolution/{a}-{b}" for a in (480, 960) for b in (480, 960))]
    else:
        stems = [s + v for s in ("station", "road") for v in ("", "-original")]
    for stem in stems:
        source = pygame.image.load(HERE / f"{stem}-480.png")
        assert source.get_size() == (640, 480)
        for level in (3, 4):
            surface = pygame.Surface((640, 480), depth=32)
            surface.blit(source, (0, 0))
            Composite(level).apply(surface)
            target = HERE / f"{stem}-rca{level}.png"
            pygame.image.save(surface, target)
            actual = pygame.image.load(target)
            assert pygame.image.tobytes(actual, "RGB") == pygame.image.tobytes(surface, "RGB")
            assert pygame.image.tobytes(source, "RGB") != pygame.image.tobytes(actual, "RGB")
            print(target.name, actual.get_size())


if __name__ == "__main__":
    render()

