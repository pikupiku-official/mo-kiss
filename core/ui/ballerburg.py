"""Phone adaptation of Eckhard Kruse's Ballerburg (Atari ST, 1987).

First castle coordinates from BALLER.DAT, ballistics from the 1989 C listing.
https://www.eckhardkruse.net/atari_st/baller.html
"""
from math import cos, radians, sin
from random import Random

import pygame as pg

from core.ui.classic import INK, PAPER


# Use the original 640-unit field for simulation. Screen y grows downwards.
WALL = ((0, 0), (0, 30), (5, 55), (30, 55), (10, 45), (10, 30),
        (30, 30), (75, 65), (80, 60), (70, 50), (70, 35), (90, 35),
        (100, 45), (100, 60), (130, 60), (130, 0))
ROOFS = (((5, 55), (18, 70), (30, 55)), ((100, 60), (115, 70), (130, 60)))
GROUND = 94
FRAME_MS = 40


def _screen(x, height):
    return round(x * 111 / 639), GROUND - round(height * 0.175)


class Ballerburg:
    def __init__(self):
        self.rng = Random()
        self.wind = self.rng.randrange(-30, 30)
        self.angle, self.powder = 45, 12
        self.hp = [2, 2]
        self.cpu = False
        self.path = []
        self.frame = 0
        self.deadline = None
        self.message = ""
        self.mountain = [max(0, 140 - abs(x - 56)*5 + round(7*sin(x/3))) for x in range(112)]

    def _trajectory(self, angle, powder):
        # Second cannon of castle 1 at (70,36), plus the muzzle offset.
        x, height = 87, 46
        speed = .4 + .25 * powder
        vx, vy = speed*cos(radians(angle)), speed*sin(radians(angle))
        if self.cpu:
            x, vx = 639 - x, -vx
        path = []
        while True:
            x += vx
            height += vy
            vy -= .02
            vx += (self.wind/2 - vx)/5000
            col, row = _screen(x, height)
            path.append((col, row))
            if not 0 <= col < 112:
                return path, False
            if height <= 65 and (x <= 130 if self.cpu else x >= 509):
                return path, True
            if height <= self.mountain[col]:
                return path, False

    def _fire(self, now):
        angle, powder = self.angle, self.powder
        if self.cpu:
            # Aim for a high arc, with a small ranging error.
            angle = self.rng.randint(51, 59)
            choices = range(9, 16)
            powder = min(choices, key=lambda p: abs(self._trajectory(angle, p)[0][-1][0] - 16))
            powder += self.rng.choice((-1, 0, 0, 1))
        self.path, self.hit = self._trajectory(angle, powder)
        self.frame = 0
        self.deadline = now + FRAME_MS
        self.message = ""

    def press(self, key, now):
        if self.deadline is not None or not all(self.hp):
            return
        if key in (pg.K_UP, pg.K_DOWN):
            self.angle = max(5, min(85, self.angle + (1 if key == pg.K_UP else -1)))
        elif key in (pg.K_RIGHT, pg.K_LEFT):
            self.powder = max(5, min(20, self.powder + (1 if key == pg.K_RIGHT else -1)))
        elif key in (pg.K_RETURN, pg.K_KP_ENTER):
            self._fire(now)

    def update(self, now):
        if self.deadline is None or now < self.deadline:
            return
        if self.message:
            self.message = ""
            self.path = []
            self.cpu = not self.cpu
            self.wind = int(self.wind * .9) + self.rng.randrange(-6, 6)
            self.deadline = None
            if self.cpu:
                self._fire(now)
            return
        self.frame += 4 * (1 + (now - self.deadline)//FRAME_MS)
        if self.frame < len(self.path):
            self.deadline = now + FRAME_MS
            return
        self.frame = len(self.path) - 1
        self.message = "はずれ"
        if self.hit:
            self.hp[1 - self.cpu] -= 1
            self.message = "被弾！" if self.cpu else "命中！"
        self.deadline = now + 800
        if not all(self.hp):
            self.message = "負け…" if self.cpu else "勝利！"
            self.deadline = None

    def draw(self, panel, font):
        status = self.message or ("敵発射" if self.cpu else "自　軍")
        font._write(panel, 0, 14, status, 14, color=INK)
        font._write(panel, 56, 14, f"風{self.wind:+3d}", 14, color=INK)
        font._write(panel, 0, 28, f"角{self.angle:02d} 火{self.powder:02d}", 14, color=INK)
        for side, hp in enumerate(self.hp):
            def point(x, y):
                return _screen(639-x if side else x, y)

            for shape in (WALL, *ROOFS):
                pg.draw.polygon(panel, INK, [point(*p) for p in shape])
            for x in (18, 55, 115):
                pg.draw.rect(panel, PAPER, (*point(x, 22), 2, 3))
            for i in range(hp):
                panel.fill(INK, (*point(26 + i*32, 124), 4, 3))
            angle = radians(55 if side else self.angle)
            pg.draw.line(panel, INK, point(80, 42), point(80+45*cos(angle), 42+45*sin(angle)), 2)
        for x, h in enumerate(self.mountain):
            top = GROUND - round(h*.175)
            panel.fill(INK, (x, top, 1, GROUND-top+2))
            for y in range(top+3+x%2, GROUND, 3):
                panel.set_at((x, y), PAPER)
        if self.path:
            # Keep high shots visible below the instrument panel.
            for i in range(max(0, self.frame-24), self.frame, 6):
                x, y = self.path[i]
                panel.set_at((x, max(44, y)), INK)
            x, y = self.path[self.frame]
            pg.draw.circle(panel, INK, (x, max(44, y)), 5 if self.message else 2,
                           1 if self.message else 0)
