"""Short in-world lines for June 1999. Sources are linked in docs/ロード画面見本.html."""

from random import Random

TIPS = (
    "国分寺駅は今年で110歳。国分寺市は、まだ34歳。",
    "国分寺のペンシルロケットって、長さ23センチで、真横に飛ぶんだよ。",
    "お鷹の道を散歩すると、足もとを名水百選の水が流れてる。",
    "恋ヶ窪の「姿見の池」、昔は宿場の遊女の鏡がわりだったんだって。",
    "今年のお正月から、携帯もＰＨＳも電話番号が１ケタ増えてるよ。",
    "ｉモードの絵文字は176種類。どれもたった12×12ドット。",
    "ロボット犬のＡＩＢＯ、もう売り切れだって。３千台がたった20分で！",
    "今年からユーロで支払えるのに、まだお札も硬貨も出回ってないんだって。",
    "太陽からいちばん遠い惑星、２月からまた冥王星だよ。20年ぶり。",
    "気球の連続飛行記録は、いまや19日と21時間47分。あと少しで20日！",
)

_rng = Random()
_remaining = []
_last = None


def next_tip():
    """Shuffle independently of game logic and avoid repeats at cycle boundaries."""
    global _last
    if not _remaining:
        _remaining.extend(TIPS)
        _rng.shuffle(_remaining)
        if _remaining[-1] == _last:
            _remaining[0], _remaining[-1] = _remaining[-1], _remaining[0]
    _last = _remaining.pop()
    return _last
