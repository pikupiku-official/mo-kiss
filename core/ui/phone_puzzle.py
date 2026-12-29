"""Original LCD implementation of the 19th-century fifteen puzzle."""
from random import Random

import pygame as pg

from core.ui.classic import INK


GOAL = (*range(1, 16), 0)
STEPS = {pg.K_UP: -4, pg.K_DOWN: 4, pg.K_LEFT: -1, pg.K_RIGHT: 1}


def _neighbors(blank):
    for step in STEPS.values():
        target = blank + step
        if 0 <= target < 16 and (abs(step) == 4 or blank // 4 == target // 4):
            yield target


class FifteenPuzzle:
    def __init__(self):
        # Shuffle by legal moves without consuming the story's random stream.
        rng = Random()
        self.tiles = list(GOAL)
        previous = None
        while self.solved:
            for _ in range(32):
                blank = self.tiles.index(0)
                target = rng.choice([i for i in _neighbors(blank) if i != previous])
                self._slide(blank, target)
                previous = blank
        self.moves = 0

    @property
    def solved(self):
        return tuple(self.tiles) == GOAL

    def _slide(self, blank, target):
        self.tiles[blank], self.tiles[target] = self.tiles[target], 0

    def move(self, key):
        blank = self.tiles.index(0)
        target = blank + STEPS[key]
        if not self.solved and target in _neighbors(blank):
            self._slide(blank, target)
            self.moves += 1

    def draw(self, panel, font):
        for index, tile in enumerate(self.tiles):
            x, y = 1 + index % 4 * 20, 16 + index // 4 * 20
            if tile:
                pg.draw.rect(panel, INK, (x, y, 19, 19), 1, border_radius=3)
                font._write(panel, x + (6 if tile < 10 else 3), y + 2, str(tile), 14, color=INK)
            else:
                panel.fill(INK, (x + 7, y + 7, 5, 5))
        font._write(panel, 84, 18, "手数", 14, color=INK)
        count = str(self.moves)
        size = min(14, 56 // len(count))
        font._write(panel, 112 - len(count)*(size//2), 35, count, size, color=INK)
        panel.fill(INK, (85, 54, 25, 1))
        font._write(panel, 84, 62, "完成" if self.solved else "１５", 14, color=INK)
        if self.solved:
            font._write(panel, 84, 78, "！！", 14, color=INK)
        else:
            font._write(panel, 82, 80, "パズル", 10, color=INK)
