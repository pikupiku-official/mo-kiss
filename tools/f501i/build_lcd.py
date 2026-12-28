"""Pack the 640x480 study, the project font's actual dots and JS into one offline file."""
import base64
import json
import argparse
from pathlib import Path

import cv2
import numpy as np
import pygame.freetype as ft

from button_poses import BUTTONS
from preview import BACKDROPS, BG, OUT, ROOT, read

HERE = Path(__file__).resolve().parent
LCD = OUT / "lcd"
W, H = 87, 84


def png(data):
    return "data:image/png;base64," + base64.b64encode(cv2.imencode(".png", data)[1]).decode()


def glyphs(program):
    ft.init()
    font = ft.Font(str(ROOT / "fonts/MokissGothic.ttc"), 12)
    font.antialiased = False
    font.use_bitmap_strikes = True
    result = {}
    for ch in sorted(set(program)):
        if ch.isascii() and ch not in "0123456789:/.- ":
            continue
        data, (w, h) = font.render_raw(ch)
        assert h == 12 and w in (6, 12), (ch, w, h)
        result[ch] = [w, *[sum(int(bool(data[y*w+x])) << x for x in range(w)) for y in range(h)]]
    return result


def assets(photographic=False):
    photos, maps = {}, {}
    poses = ["idle", *BUTTONS, *(key+"-lift" for key in BUTTONS)]
    rises = ["rise1", "rise2", "rise3", "rise4"]
    target = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    # Freeze the common part of the shot. Avoid dancing dither from independent renders.
    idle = read(LCD / "idle-plate.png")
    for pose in poses + rises:
        if photographic and pose != "rise1":
            frame = read(LCD / "photo" / "plates" / (pose + ".png"))
        else:
            frame = read(LCD / (pose + "-plate.png"))
        assert frame.shape == (480, 640, 4)
        # The hand always enters through the bottom, never the right edge.
        assert frame[-1, :, 3].any() and not frame[:, -1, 3].any(), pose
        if pose == "rise1":
            rows, cols = np.nonzero(frame[:, :, 3])
            assert rows.min() >= 440 and cols.min() >= 440
        if pose in poses:
            report = json.loads((LCD / (pose + "-contact.json")).read_text())
            assert not report["self_intersections"] and not report["overlap_pairs"], pose
            if pose in BUTTONS:
                assert report["thumb_to_key_mm"] <= .25, pose
        info = json.loads((LCD / (pose + ".json")).read_text())
        quad = np.float32(info["lcd"])
        if pose in poses[1:]:
            assert np.array_equal(quad, np.float32(maps["idle"]["quad"]))
            if not photographic:
                frame[:228] = idle[:228]
                frame[:, :268] = idle[:, :268]
        frame[frame[:, :, 3] == 0] = 0
        photos[pose] = png(frame)
        maps[pose] = dict(quad=quad.tolist(), inverse=cv2.getPerspectiveTransform(quad, target).flatten().tolist())
    bg = read(BG / BACKDROPS["indoor"])[:, :, :3]
    assert bg.shape == (480, 640, 3)
    photos["room"] = png(bg)
    photos["focus"] = png(np.rint(cv2.GaussianBlur(bg, (9, 9), 1.6)*.79).astype(np.uint8))
    return dict(photos=photos, maps=maps, width=W, height=H, photographic=photographic)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--photo",action="store_true",help="Pack the separate photo hand study")
    args = parser.parse_args()
    program = (HERE / "menu.js").read_text(encoding="utf8")
    template = (HERE / "lcd.html").read_text(encoding="utf8")
    pack = dict(**assets(args.photo), glyphs=glyphs(program))
    html = template.replace("/*program*/", program).replace("/*photos*/", json.dumps(pack, separators=(",", ":")))
    output = (LCD / "photo" if args.photo else LCD) / "menu.html"
    output.write_text(html, encoding="utf8")
    print(output, output.stat().st_size)
