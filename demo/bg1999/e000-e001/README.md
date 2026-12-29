# E000・E001　1999年6月の背景

[変更前と本編用の比較](../../../docs/E000-E001背景確認.html) ／ [制作マスター](../../../images/BG_1999) ／ [本編用480p](../../../images/BG_1999_480p) ／ [生成指示](prompts.txt)

## E000　ベルリン

4枚ともWikimedia Commonsの写真を使用。配信元の幅1280pxのJPEGをデコードしてPNGに保存した。生成、描き足し、シャープ化は行っていない。出典の日付と使用条件は各写真のリンクから確認できる。

| KSの背景名 | 写真・作者 | 権利表示 | 使った範囲 |
|---|---|---|---|
| ベルリンの壁崩壊 | [Berlin-Mauerfall-2-10-November-1989](https://commons.wikimedia.org/wiki/File:Berlin-Mauerfall-2-10-November-1989.jpg)　Vietinghoff | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.ja) | 1280×855 全体 |
| ベルリンの壁破壊 | [Berlin-Mauerfall-3-10-November-1989](https://commons.wikimedia.org/wiki/File:Berlin-Mauerfall-3-10-November-1989.jpg)　Vietinghoff | CC0 1.0 | 1280×1666 全体 |
| berline wall demolished | [Berlin-Mauerfall-1-10-November-1989](https://commons.wikimedia.org/wiki/File:Berlin-Mauerfall-1-10-November-1989.jpg)　Vietinghoff | CC0 1.0 | 1280×804 全体 |
| ベルリンの壁1999 | [Berlino Love Parade 1998](https://commons.wikimedia.org/wiki/File:Berlino_Love_Parade_1998.jpg)　Ago76 | 作者が全世界でパブリックドメインに指定 | 1280×864 の左上 (305, 0) から562×864 |

連作のファイル名は1989年11月10日を示す。Commonsの日付欄は2025年のデジタル化時刻と一致する。4枚目の旧写真の幕は[1999年10月4日付の地元紙](https://www.tagesspiegel.de/berlin/alex-poster-erinnert-an-die-demonstration-vom-4-11-1989-621346.html)によると前日に掲出。6月1日の課題より前の1998年7月11日に撮られた街路で、統一後の人の往来を表した。KSの右寄せと縦長の構成を保つため、左右を切り出した。

旧素材は制作手順どおり `images/BG` に残る。配布物に旧ベルリン写真を含める場合は別途利用条件の確認が必要。

## E001　国分寺の朝

国分寺駅の通路はDSCN3811を使用。撮影時の人の動きとぶれを維持し、服と撤去物の範囲だけを編集した。

- **車窓⑥**　柱上部の緑の枠は[西武国分寺線の駅番号](https://www.seiburailway.jp/railway/station/kokubunji/)と推定。[ナンバリングの導入時期](https://www.tetsudo.com/news/727/)に合わせて、柱の地色で埋めた。文字は元から流れていて判読できない。変更は960pの座標で x=904〜927、y=432〜462 の範囲内。黄色いモナコの広告は原版のまま。掲出年は未確認。
- **車窓⑦**　[西武鉄道の発表](https://www.seiburailway.jp/file.jsp?news%2Fnews-release%2F2020%2F20210222_kokubunji_platformdoor.pdf=)によると国分寺駅5番ホームのホームドアは2021年3月使用開始。[試作](held/車窓⑦.png)の床、足元、アート撤去後の壁、紙面を読む乗客を再利用し、新規生成は行っていない。足元は原版で隠れていたため推定。広告と自販機は年代を特定できず、元の看板と商品窓を残した。柱は車窓⑥と同様に駅番号を除き、縦書きの「こくぶんじ」に横ぶれを加えた。1999年当時の書体と配色は未確認。
- **混んでいる国分寺駅改札内**　[国分寺駅の通路](../gate/README.md)。左の産婦人科広告と右の自販機などを除去し、配管、機器と7番線案内は残した。E004Sでも中央を1.1倍にして使用する。
- **通学路②**　[日本信号の電球式を参考にした復元案と生成指示](../route02/README.md)。青緑のレンズと暖白色の歩行者、上下の支持腕を再現した。現地の機種は未確認。遠景の料金看板などは原版に戻し、植え込み脇の車を消した箇所は前回のまま。

## 確認

[共通手順](../../../docs/背景の1999年化.md)で本編用PNGを作り、下記をプロジェクト直下で実行する。比較ページのRCA表示は、最後のコマンドが生成する `outputs/bg1999/e000-e001` の画像を使う。背景のみを台本の位置と倍率で描画する。国分寺駅の変更前はDSCN3811を同じ範囲で切り出した画像。ほかの変更前は従来の480pキャッシュがあればそれを使い、なければ原版に戻る。

```powershell
node tools/build_backgrounds.cjs --1999
node tools/build_backgrounds.cjs --check
python tools/preview_backgrounds.py
python demo/bg1999/e000-e001/preview.py
```
