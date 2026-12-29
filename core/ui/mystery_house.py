"""Japanese short edition of Ken and Roberta Williams' Mystery House (1980).

data/mystery_house.json contains line coordinates from the 1987 PD release,
MYSTHOUS.DSK, files BLOCK1..19 (zero-based picture ids, 0/0 lifts the pen,
255/255 ends a picture). Source https://www.scummvm.org/games/
MYSTHOUS.zip SHA256 ada412228a149394489b28c6c7f9ebab0722b52e04732fd0aa22949673cfa3a0
"""
import json
from functools import lru_cache
from pathlib import Path

import pygame as pg

from core.path_utils import get_project_root
from core.ui.classic import INK, PAPER


@lru_cache(maxsize=1)
def _pictures():
    return json.loads(Path(get_project_root(), "data", "mystery_house.json").read_text("utf8"))


# Picture, caption, exits. An action can require a clue before it succeeds.
ROOMS = {
    "yard": (2, "謎の洋館", [("玄関へ", "porch")]),
    "porch": (0, "扉に手紙が…", [("手紙を読む", "letter"), ("扉を開ける", "hall")]),
    "letter": (0, "宝石は館の中", [("中に入る", "hall")]),
    "hall": (3, "玄関ホール", [("台所へ", "kitchen"), ("食堂へ", "dining"),
                         ("二階へ", "landing"), ("外へ出る", "exit", "key", "鍵がかかってる")]),
    "kitchen": (12, "台所", [("棚を開ける", "+matches"), ("流しを見る", "+knife"),
                        ("水をくむ", "+water"), ("玄関へ", "hall")]),
    "dining": (27, "食堂のろうそく", [("火をつける", "fire", "matches", "マッチがない"),
                            ("玄関へ", "hall")]),
    "fire": (27, "敷物に引火！", [("水をかける", "rug"),
                        ("踏み消す", "burn")]),
    "rug": (48, "焼け跡に光る物", [("拾う", "+small"), ("玄関へ", "hall")]),
    "landing": (31, "二階の廊下", [("書斎へ", "study"), ("浴室へ", "bath"),
                          ("屋根裏へ", "attic"), ("一階へ", "hall")]),
    "bath": (44, "浴室", [("タオルを取る", "+towel"), ("廊下へ", "landing")]),
    "study": (5, "書斎の額縁", [("額を外す", "switch", "knife", "刃物が必要だ"),
                        ("廊下へ", "landing")]),
    "switch": (5, "額の裏にボタン", [("押す", "passage"), ("廊下へ", "landing")]),
    "passage": (6, "隠し扉が開いた", [("地下へ", "cellar"), ("廊下へ", "landing")]),
    "cellar": (45, "地下の苔むす壁", [("鍵を拾う", "+key"), ("苔を拭う", "brick", "towel", "布が必要だ"),
                          ("書斎へ", "passage")]),
    "brick": (45, "浮いたレンガ", [("引き抜く", "hole"), ("地下室へ", "cellar")]),
    "hole": (30, "壁の奥に宝石！", [("宝石を取る", "+gems"), ("穴を進む", "tree"),
                          ("地下室へ", "cellar")]),
    "tree": (18, "森の松の木", [("木に登る", "scope"), ("穴へ戻る", "hole")]),
    "scope": (20, "枝に望遠鏡が…", [("のぞく", "+trap"), ("木を下りる", "tree")]),
    "attic": (41, "屋根裏", [("物置へ", "store"), ("天井を見る", "tower", "trap", "暗くて見えない"),
                       ("廊下へ", "landing")]),
    "store": (42, "鍵のかかった箱", [("箱を開ける", "+gun", "small", "小さな鍵が要る"),
                          ("屋根裏へ", "attic")]),
    "tower": (43, "刃物を持つ女！", [("銃を撃つ", "safe", "gun", "銃がない！"),
                         ("話しかける", "dead"), ("逃げる", "attic")]),
    "safe": (43, "犯人はデイジー", [("屋根裏へ", "attic")]),
    "exit": (1, "扉が開いた", [("脱出する", "win", "gems", "宝石がまだだ"),
                       ("館に戻る", "hall")]),
    "win": (2, "宝石と共に脱出", [("もう一度", "yard")]),
    "burn": (27, "炎に包まれた…", [("やり直す", "yard")]),
    "dead": (43, "刺された…", [("やり直す", "yard")]),
}
FOUND = {"matches": "マッチを入手", "knife": "ナイフを入手", "water": "水差しは満杯",
         "small": "小さな鍵を入手", "towel": "タオルを入手", "key": "玄関の鍵を入手",
         "gems": "宝石を入手", "trap": "屋根裏に隠し戸", "gun": "拳銃を入手"}


class MysteryHouse:
    def __init__(self):
        self.room = "yard"
        self.items = set()
        self.index = 0
        self.message = ""

    @property
    def actions(self):
        return [a for a in ROOMS[self.room][2] if not a[1].startswith("+") or a[1][1:] not in self.items]

    def press(self, key):
        actions = self.actions
        self.message = ""
        if key not in (pg.K_RETURN, pg.K_KP_ENTER):
            step = -1 if key in (pg.K_LEFT, pg.K_UP) else 1
            self.index = (self.index + step) % len(actions)
            return
        _, target, *condition = actions[self.index]
        if condition and condition[0] not in self.items:
            self.message = condition[1]
            return
        self.index = 0
        if target.startswith("+"):
            self.items.add(target[1:])
            self.message = FOUND[target[1:]]
            if self.room == "rug":
                self.room = "hall"
        elif target == "rug" and "water" not in self.items:
            self.room = "burn"
        elif target == "win" and "safe" not in self.items:
            self.room = "dead"
        else:
            if target == "yard":
                self.items.clear()
            if target == "safe":
                self.items.add("safe")
            if target == "tower" and "safe" in self.items:
                target = "safe"
            if target == "dining" and "small" in self.items:
                target = "rug"
            self.room = target

    def draw(self, panel, font):
        picture, caption, _ = ROOMS[self.room]
        if self.room == "rug" and "small" in self.items:
            caption = "敷物の焼け跡"
        panel.fill(INK, (0, 14, 112, 55))

        def sketch(number, dx=0, dy=0):
            for line in _pictures()[str(number)]:
                points = [(round((x+dx)*111/255), 14+round((y+dy)*54/159)) for x, y in line]
                pg.draw.lines(panel, PAPER, False, points)

        sketch(picture)
        if self.room == "store":
            sketch(86 if "gun" in self.items else 85, 96, 112)
        elif self.room == "tower":
            sketch(88, 98, 65)
        elif self.room == "porch":
            sketch(66, 109, 112)
        caption = self.message or caption
        font._write(panel, 56 - 7*len(caption), 69, caption, 14, color=INK)
        label = self.actions[self.index][0]
        panel.fill(INK, (0, 83, 112, 15))
        font._write(panel, 56 - 7*len(label), 83, label, 14, color=PAPER)
        if len(self.actions) > 1:
            for x, dx in ((2, 5), (109, -5)):
                pg.draw.polygon(panel, PAPER, [(x, 90), (x+dx, 86), (x+dx, 94)])
