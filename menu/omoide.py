"""おもいで君1.0. All Win95 controls and hit targets use the photo's 640×480 grid."""

from functools import lru_cache

import pygame as pg

from core.ui.pixel_text import PixelText, measure

GLASS = pg.Rect(96, 15, 448, 336)
POWER = pg.Rect(516, 435, 39, 38)
ROWS = tuple(pg.Rect(110, 61 + i * 21, 195, 21) for i in range(10))
PREVIEW = pg.Rect(322, 49, 208, 156)
EXECUTE = pg.Rect(320, 275, 101, 25)
CANCEL = pg.Rect(431, 275, 101, 25)
ANSWER = (pg.Rect(232, 205, 82, 25), pg.Rect(326, 205, 82, 25))
CLOSE = pg.Rect(526, 18, 16, 15)
NAVY, FACE, LIGHT, WHITE = (0, 0, 128), (192,) * 3, (223,) * 3, (255,) * 3
BLACK, SHADE = (0,) * 3, (128,) * 3


@lru_cache(None)
def floppy_icon(size):
    """Two separately drawn, palette-indexed icons, no interpolation."""
    icon = pg.Surface((size, size), pg.SRCALPHA)
    if size == 16:
        rows = [
            " .............  ",
            ".bWWWWWWWWWWbb. ",
            ".bWrRRRRRRRWbn. ",
            ".bWwwwwwwwwWbn. ",
            ".bWssssssssWbn. ",
            ".bWwwwwwwwwWbn. ",
            ".bWssssssssWbn. ",
            ".bWWWWWWWWWbbn. ",
            ".bbbbbbbbbbbbn. ",
            ".bb........bbn. ",
            ".bb.sWWWWs.bbn. ",
            ".bb.sWW.nn.bbn. ",
            ".bb.sWW.nn.bwn. ",
            ".nb.sWW.nn.bbn. ",
            ".nn.ssssss.nnn. ",
            " .............  ",
        ]
        palette = {
            ".": BLACK,
            "b": (0, 0, 255),
            "n": NAVY,
            "W": WHITE,
            "s": SHADE,
            "w": FACE,
            "r": (255, 0, 0),
            "R": (128, 0, 0),
        }
        for y, row in enumerate(rows):
            for x, dot in enumerate(row):
                if dot != " ":
                    icon.set_at((x, y), palette[dot])
    else:
        pg.draw.polygon(icon, BLACK, [(1, 1), (26, 1), (30, 5), (30, 30), (1, 30)])
        pg.draw.polygon(icon, NAVY, [(2, 2), (25, 2), (29, 6), (29, 29), (2, 29)])
        icon.fill((0, 0, 255), (2, 2, 25, 25))
        icon.fill((0, 128, 128), (3, 3, 1, 24))
        icon.fill(WHITE, (6, 2, 18, 14))
        icon.fill((128, 0, 0), (6, 2, 18, 3))
        for y in (8, 11, 14):
            icon.fill(FACE, (7, y, 16, 1))
        icon.fill(BLACK, (6, 18, 19, 12))
        icon.fill(SHADE, (8, 19, 15, 11))
        icon.fill(FACE, (9, 19, 13, 10))
        icon.fill(WHITE, (9, 19, 1, 10))
        icon.fill(BLACK, (16, 20, 4, 8))
        icon.fill(NAVY, (17, 21, 3, 7))
        icon.fill(WHITE, (26, 24, 2, 2))
    return icon


@lru_cache(None)
def arrow():
    pointer = pg.Surface((13, 20), pg.SRCALPHA)
    outline = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 17), (7, 11), (12, 11)]
    pg.draw.polygon(pointer, WHITE, outline)
    pg.draw.polygon(pointer, BLACK, outline, 1)
    return pointer


def bevel(screen, rect, pressed=False):
    r = pg.Rect(rect)
    colors = ((SHADE, WHITE), (BLACK, LIGHT)) if pressed else ((WHITE, BLACK), (LIGHT, SHADE))
    for upper, lower in colors:
        screen.fill(upper, (r.x, r.y, r.w, 1))
        screen.fill(upper, (r.x, r.y, 1, r.h))
        screen.fill(lower, (r.x, r.bottom - 1, r.w, 1))
        screen.fill(lower, (r.right - 1, r.y, 1, r.h))
        r.inflate_ip(-2, -2)


def focus(screen, rect, color):
    for x in range(rect.left, rect.right, 2):
        screen.set_at((x, rect.top), color)
        screen.set_at((x, rect.bottom - 1), color)
    for y in range(rect.top, rect.bottom, 2):
        screen.set_at((rect.left, y), color)
        screen.set_at((rect.right - 1, y), color)


class Omoide:
    def __init__(self):
        self.typeface = PixelText()
        self.surface = pg.Surface((640, 480))

    def text(self, x, y, text, size=14, color=BLACK, *, width=None, center=False, bold=False):
        if width and measure(text) * size // 20 > width:
            while text and measure(text + "…") * size // 20 > width:
                text = text[:-1]
            text += "…"
        if center:
            x -= measure(text) * size // 40
        self.typeface._write(self.surface, x, y, text, size, color=color)
        if bold:
            self.typeface._write(self.surface, x + 1, y, text, size, color=color)

    def button(self, rect, caption, pressed=False, *, enabled=True, default=False):
        frame = pg.Rect(rect)
        self.surface.fill(FACE, frame)
        if default and enabled:
            pg.draw.rect(self.surface, BLACK, frame, 1)
            frame.inflate_ip(-2, -2)
        bevel(self.surface, frame, pressed)
        x, y = frame.center
        d = int(pressed)
        if not enabled:
            self.text(x + 1, y - 6, caption, 14, WHITE, center=True)
        self.text(x + d, y - 7 + d, caption, 14, BLACK if enabled else SHADE, center=True)
        if default and enabled:
            focus(self.surface, frame.inflate(-8, -8), BLACK)

    def header(self, active, mode):
        s = self.surface
        s.fill(NAVY if active else SHADE, (96, 15, 448, 21))
        s.blit(floppy_icon(16), (99, 18))
        self.text(119, 18, "おもいで君1.0  -  " + mode, 16, WHITE, bold=True)
        for x in (492, 508, 526):
            s.fill(FACE, (x, 18, 16, 15))
            bevel(s, (x, 18, 16, 15))
        s.fill(SHADE, (496, 28, 7, 2))
        pg.draw.rect(s, SHADE, (512, 21, 8, 7), 1)
        pg.draw.rect(s, SHADE, (511, 23, 7, 6), 1)
        for dy in (0, 1):
            pg.draw.line(s, BLACK, (530, 22 + dy), (537, 29 + dy))
            pg.draw.line(s, BLACK, (537, 22 + dy), (530, 29 + dy))

    def taskbar(self, clock):
        s = self.surface
        s.fill(WHITE, (96, 324, 448, 1))
        bevel(s, (98, 327, 78, 22))
        flag = (
            "            ####",
            "         ####gg#",
            "   #  ###rr#ggg#",
            " #  # #rrr#ggg# ",
            "    # #rrr#ggg# ",
            "  #  #rrr#####  ",
            " # # #####yyy#  ",
            "   # #bbb#yyy#  ",
            "# # #bbb#yyy#   ",
            "  # #bbb#yy##   ",
            " # #bbb####     ",
            "   #####        ",
            " # ##           ",
        )
        colors = {"#": BLACK, "r": (255, 0, 0), "g": (0, 128, 0), "b": (0, 0, 255), "y": (255, 255, 0)}
        for y, line in enumerate(flag):
            for x, pixel in enumerate(line):
                if pixel != " ":
                    s.set_at((101 + x, 332 + y), colors[pixel])
        self.text(119, 331, "スタート", 14, bold=True)
        s.fill(LIGHT, (181, 327, 152, 22))
        bevel(s, (181, 327, 152, 22), True)
        s.blit(floppy_icon(16), (187, 331))
        self.text(207, 331, "おもいで君1.0", 14, bold=True)
        bevel(s, (462, 327, 79, 22), True)
        pg.draw.polygon(
            s, BLACK, [(468, 336), (472, 336), (477, 331), (477, 345), (472, 340), (468, 340)]
        )
        pg.draw.polygon(
            s, (255, 255, 0), [(469, 337), (473, 337), (476, 334), (476, 342), (473, 339), (469, 339)]
        )
        pg.draw.lines(s, BLACK, False, [(479, 335), (481, 338), (479, 341)])
        self.text(510, 331, clock, 14, center=True)

    def draw(self, selector, clock):
        s = self.surface
        s.fill(FACE, GLASS)
        saving = selector.mode == "save"
        mode = "セーブ" if saving else "ロード"
        selected = selector.selected
        current = selector.slots[selected] if selected >= 0 else None
        confirming = selector.confirming
        self.header(not confirming, mode)
        self.text(109, 41, "記録一覧", 14)
        area = ROWS[0].union(ROWS[-1])
        bevel(s, area.inflate(4, 4), True)
        s.fill(WHITE, area)
        for i, (row, slot) in enumerate(zip(ROWS, selector.slots)):
            color = BLACK if selector.enabled(i) else SHADE
            if i == selected:
                s.fill(NAVY, row)
                color = WHITE
                if not confirming:
                    focus(s, row.inflate(-2, -2), WHITE)
            self.text(row.x + 7, row.y + 3, f"{i + 1:02}", 16, color)
            self.text(row.x + 38, row.y + 3, slot.label, 16, color, width=153)
        bevel(s, PREVIEW.inflate(4, 4), True)
        if current and current.thumbnail:
            s.blit(current.thumbnail, PREVIEW)
        else:
            s.fill((128, 128, 128), PREVIEW)
            s.blit(floppy_icon(32), (410, 98))
            empty = "データなし" if not current or not current.exists else "画像なし"
            self.text(426, 141, empty, 14, WHITE, center=True)
        if current and current.exists:
            info = current.metadata
            self.text(322, 211, info.get("player_name", ""), 16, width=206)
            self.text(322, 232, info.get("game_year", ""), 14, width=206)
            self.text(
                322, 250, info.get("game_date_period") or info.get("game_time", ""), 14, width=206
            )
        used = sum(slot.exists for slot in selector.slots)
        self.text(110, 281, f"使用中  {used} / 10 件", 14)
        self.button(EXECUTE, mode, selector.pressed == EXECUTE, enabled=selected >= 0, default=True)
        self.button(CANCEL, "キャンセル", selector.pressed == CANCEL)
        bevel(s, (99, 303, 442, 20), True)
        status = selector.message or (current.error if current else "")
        if not status:
            status = "保存先を選択してください。" if saving else "読み込む記録を選択してください。"
        self.text(105, 306, status, 14, width=430)
        self.taskbar(clock)
        if confirming:
            self.dialog(selector)
        return s.subsurface(GLASS)

    def dialog(self, selector):
        s = self.surface
        dialog = pg.Rect(154, 116, 332, 127)
        s.fill(FACE, dialog)
        bevel(s, dialog)
        s.fill(NAVY, (157, 119, 326, 20))
        self.text(162, 122, "おもいで君1.0", 14, WHITE, bold=True)
        s.blit(floppy_icon(32), (170, 154))
        self.text(
            211,
            152,
            f"記録 {selector.selected + 1:02} を"
            + ("上書きしますか？" if selector.mode == "save" else "読み込みますか？"),
            16,
        )
        self.text(
            211,
            176,
            ("元の記録は消えます。" if selector.mode == "save" else "保存していない内容は失われます。"),
            14,
        )
        for i, (button, caption) in enumerate(zip(ANSWER, ("はい", "いいえ"))):
            self.button(button, caption, selector.pressed == button, default=selector.answer == i)
