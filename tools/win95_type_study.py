"""Rebuild the offline typography study on Windows. Does not start a game."""

import base64
from collections import Counter
from functools import lru_cache
import io
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(SDL_VIDEODRIVER="dummy", QT_QPA_PLATFORM="offscreen")

import pygame as pg
from pygame import freetype as ft

from dialogue.character_manager import _build_character_snapshot
from dialogue.text_layout import base_characters
from dialogue.text_renderer import TextRenderer

SIZE = (640, 480)
VIRTUAL = (1440, 1080)
FONTS = Path(os.environ["SystemRoot"]) / "Fonts"
WHITE = "#ffffff"
NAVY = "#141936"
LILAC = "#bcb9ed"
INK = "#131426"


@lru_cache(None)
def font(face, px):
    f = ft.Font(str(FONTS / (face + ".ttc")), px)
    f.antialiased = False
    f.use_bitmap_strikes = True
    return f


def resolve(c):
    if c == "⻄":
        return "西"
    if c == "⼾":
        return "戸"
    return unicodedata.normalize("NFKC", c) if "⼀" <= c <= "⿕" else c


def audit():
    files = sorted((ROOT / "events").glob("*.ks"))
    lines = []
    for p in files:
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            if line.lstrip().startswith((";", "//", "*")):
                continue
            for quote in re.findall("「([^」]+)」", line.replace("[en]", "")):
                lines.append("".join(g.char for g in base_characters(quote.strip())))
    counts = Counter(c for s in lines for c in s if not c.isspace())
    print("KS, quotes, distinct nonspace chars", len(files), len(lines), len(counts))
    for face in ("msgothic", "msmincho"):
        f = font(face, 18)
        missing = {c for c in counts if f.get_metrics(c)[0] is None}
        print(face, "missing chars, occurrences, quotes", len(missing),
              sum(counts[c] for c in missing), sum(bool(missing.intersection(s)) for s in lines))
        print("after substitution", [c for c in counts if f.get_metrics(resolve(c))[0] is None])
    unique = {s for s in lines if s and not re.search("[A-Za-z]", s)}
    print("unique without ASCII letters", len(unique))
    for width in (20, 24, 26, 28):
        print(width, "x 3 exceeded", sum(len(s) > width * 3 for s in lines),
              "unique with simple kinsoku", sum(len(wrap(s, width)) > 3 for s in unique))


def wrap(text, width=28):
    rows = []
    while len(text) > width:
        n = width
        while n > 1 and (text[n] in "、。，．っゃゅょぁぃぅぇぉッャュョァィゥェォ！？）」』ー…" or text[n-1] in "（「『"):
            n -= 1
        rows.append(text[:n])
        text = text[n:]
    return rows + [text]


def write(target, x, y, text, px, color=WHITE, face="msgothic", spacing=0):
    f = font(face, px)
    for c in text:
        c = resolve(c)
        metric = f.get_metrics(c)[0]
        assert metric is not None, c
        rect = f.render_to(target, (x, y), c, color)
        assert target.get_rect().contains(rect), (text, rect)
        x += int(metric[4]) + spacing
    return x - spacing


def png(surface):
    data = io.BytesIO()
    pg.image.save(surface, data, "frame.png")
    return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()


class Art:
    def get_image(self, kind, part):
        folder = "01MMK" if part.startswith("MMK") else "00MST"
        return pg.image.load(ROOT / "images" / folder / (part + ".webp")).convert_alpha()


def stage(bg, poses):
    scene = pg.transform.smoothscale(pg.image.load(ROOT / "images" / "BG" / bg).convert(), VIRTUAL)
    for tag in poses:
        p = dict(re.findall(r'(\w+)="([^"]*)"', tag))
        actor, _ = _build_character_snapshot(
            {"image_manager": Art()}, p["name"], p["torso"], p, (0, 0), float(p["size"])
        )
        center = int(float(p["x"]) * VIRTUAL[0]), int(float(p["y"]) * VIRTUAL[1])
        scene.blit(actor, actor.get_rect(center=center))
    return pg.transform.scale(scene, SIZE)


def existing(name, text):
    s = pg.Surface(VIRTUAL, pg.SRCALPHA)
    renderer = TextRenderer(s)
    renderer.set_dialogue(text, name)
    renderer.skip_text()
    renderer.render_paragraph()
    assert s.get_bounding_rect().w > 300
    return pg.transform.scale(s, SIZE)


def screen_tone(solo, level):
    s = pg.Surface(SIZE, pg.SRCALPHA)
    if solo:
        s.fill((0, 0, 0, round(level * 255 / 100)))
    else:
        # 2 x 2 ordered pattern. Every unpainted pixel is fully transparent.
        tile = pg.Surface((2, 2), pg.SRCALPHA)
        for pos in [(0, 0), (1, 1), (1, 0)][:level // 25]:
            tile.set_at(pos, "black")
        for y in range(332, 464, 2):
            for x in range(20, 620, 2):
                s.blit(tile, (x, y))
        assert pg.mask.from_surface(s).count() == 600 * 132 * level // 100
    return s


def thicken(letters, weight):
    """Increase horizontal stroke width without moving baselines or advances."""
    if weight == "regular":
        return letters
    ink = pg.mask.from_surface(letters)
    extra = pg.mask.Mask(letters.get_size())
    extra.draw(ink, (1, 0))
    if weight == "medium":
        # Strengthen vertical runs, keeping isolated dots and one-pixel gaps.
        neighbors = pg.mask.Mask(letters.get_size())
        neighbors.draw(ink, (1, -1))
        neighbors.draw(ink, (1, 1))
        extra = extra.overlap_mask(neighbors, (0, 0))
        extra.erase(ink, (-1, 0))
    ink.draw(extra, (0, 0))
    return ink.to_surface(setcolor=WHITE, unsetcolor=(0, 0, 0, 0))


def message(name, lines, face, px, weight="regular"):
    s = pg.Surface(SIZE, pg.SRCALPHA)
    y = 35
    if name:
        write(s, 42, 345, name, 16, spacing=2)
        y = 373
    for line in lines:
        rows = wrap(line)
        if not name and len(rows) == 2 and len(rows[1]) <= 4:
            stop = max(line.rfind("。", 0, 28), line.rfind("、", 0, 28)) + 1
            if 10 <= stop and len(line) - stop <= 28:
                rows = [line[:stop], line[stop:]]
        for part in rows:
            end = write(s, 40, y, part, px, WHITE, face, min(2, 20 - px))
            assert end <= 600
            y += 30
        y += 12
    s = thicken(s, weight)
    x, y = (592, 444) if name else (end + 8, y - 33)
    pg.draw.polygon(s, WHITE, [(x, y), (x + 10, y), (x + 5, y + 6)])
    assert s.get_bounding_rect().bottom <= 460
    return s


def shadowed(letters, offset):
    out = pg.Surface(SIZE, pg.SRCALPHA)
    shadow = letters.copy()
    shadow.fill((0, 0, 0, 255), special_flags=pg.BLEND_RGBA_MULT)
    out.blit(shadow, (offset, offset))
    out.blit(letters, (0, 0))
    assert set(pg.image.tobytes(out, "RGBA")[3::4]) == {0, 255}
    return out


def specimen():
    s = pg.Surface((640, 266))
    s.fill(NAVY)
    sample = "放課後の教室で、もう一度。　純一  06/07"
    for i, (face, px) in enumerate([("msgothic", 12), ("msgothic", 14), ("msgothic", 16),
                                    ("msgothic", 18), ("msgothic", 20), ("msmincho", 18)]):
        y = 14 + 32 * i
        write(s, 16, y + 3, ("ＭＳ 明朝" if face == "msmincho" else "ＭＳ ゴシック") + f"  {px}", 12, LILAC)
        write(s, 156, y, sample, px, WHITE, face)
    s.fill("#c0c0c0", (0, 204, 640, 62))
    write(s, 16, 215, "起動中・・・・    ファイル(F)    セーブ    ロード    閉じる", 12, INK)
    write(s, 16, 238, "６月７日　朝　　　今日は・・・　　　何かが起こりそうだ・・・", 16, INK)
    return s


def raster_test():
    s = pg.Surface((640, 114))
    s.fill(NAVY)
    text = "純一と桃子、放課後の教室で。"
    for i, label in enumerate(("輪郭 ＋ ＡＡ", "輪郭のみ", "埋込ビットマップ")):
        f = ft.Font(str(FONTS / "msgothic.ttc"), 18)
        f.antialiased = i == 0
        f.use_bitmap_strikes = i == 2
        values = set(f.render_raw(text)[0])
        assert (len(values) > 2) == (i == 0)
        write(s, 16, 13 + 36*i, label, 12, LILAC)
        f.render_to(s, (156, 10 + 36*i), text, WHITE)
        write(s, 480, 13 + 36*i, f"{len(values)} 階調", 12, LILAC)
    return s


def save_previews(scene, underlay, layer, solo, weight):
    folder = ROOT / "outputs/win95-type-study"
    folder.mkdir(exist_ok=True, parents=True)
    levels = (35, 50, 65) if solo else (25, 50, 75)
    for key, level in zip("ABC", levels):
        if weight != "bold" and key != "B":
            continue
        preview = scene.copy()
        if not solo:
            preview.blit(underlay, (0, 0))
        preview.blit(screen_tone(solo, level), (0, 0))
        preview.blit(layer, (0, 0))
        # Keep the original B0/B1 links for the medium-weight specimens.
        prefix = key if key != "B" or weight == "medium" else weight
        pg.image.save(preview, folder / f"{prefix}{int(solo)}.png")


def main():
    pg.display.init()
    pg.display.set_mode((1, 1))
    pg.font.init()
    ft.init()
    audit()
    e = (ROOT / "events/E001.ks").read_text(encoding="utf-8-sig").splitlines()
    def find(needle):
        return next(line.strip() for line in e if needle in line)

    def quote(needle):
        return re.search("「([^」]+)」", find(needle))[1]

    poses = [find('torso="MST_T00_ARM_0006" eye="MST_F00_EYE_0001" mouth="MST_F00_MOU_0001"'),
             find('torso="MMK_T00_ARM09_CLO00" eye="MMK_F00_EYE04_00" mouth="MMK_F00_MOU02_01"')]
    data = {"sample": png(specimen()), "raster": png(raster_test())}
    underlay = pg.Surface(SIZE, pg.SRCALPHA)
    underlay.fill((0, 0, 0, 102), (20, 332, 600, 132))
    data["underlay"] = png(underlay)
    monologue = [quote(t) for t in ("見慣れた中央線", "いつだってこんな景色", "西新宿みたいな",
                                    "停車のアナウンス", "周りの人たちも降りる", "カーグラフィック", "日曜洋画劇場")]
    scenes = [stage("通学路①.JPG", poses)] + [stage("車窓" + suffix + ".jpg", [])
                                              for suffix in ("①", "②", "テニス", "線路")]
    for i, scene in enumerate(scenes):
        data[f"bg{i}"] = png(scene)
    pages = [("桃子", [quote("家族で古畑")])] + [("", monologue[:n]) for n in range(1, 8)]
    for solo, levels in ((False, (25, 50, 75)), (True, (35, 50, 65))):
        for level in levels:
            data[f"tone{int(solo)}-{level}"] = png(screen_tone(solo, level))
    for page, (name, lines) in enumerate(pages):
        data[f"old{page}"] = png(existing(name, lines[-1]))
        for face in ("msgothic", "msmincho"):
            for px in (16, 18, 20):
                for weight in ("regular", "medium", "bold"):
                    letters = message(name, lines, face, px, weight)
                    for d in (1, 2):
                        layer = shadowed(letters, d)
                        data[f"{page}-{face}-{px}-{d}-{weight}"] = png(layer)
                        if (page in (0, 7) and face == "msgothic" and px == 18
                                and d == 2 and "--preview" in sys.argv):
                            save_previews(scenes[4 if page else 0], underlay, layer, bool(page), weight)
    doc = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    (ROOT / "docs/Win95文字比較.html").write_text(doc.replace("/*DATA*/", json.dumps(data)), encoding="utf-8")


if __name__ == "__main__":
    main()
