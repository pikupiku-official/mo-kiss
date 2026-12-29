# 通学路①　国分寺本町一丁目

[撮影原版](../../../images/BG/通学路①.JPG) ／ [960pマスター](../../../images/BG_1999/通学路①.png) ／ [本編用480p](../../../images/BG_1999_480p/通学路①.png) ／ [生成指示](prompt.txt)

E001の朝。信号と自販機は[960p比較版](../resolution/README.md)から引き継ぎ、試作のポスターは原版の配電盤に戻した。赤い初代ホンダ・トゥデイGが手前の車線を左へ横切る。運転席は右端の外に置き、車体と前輪に走行ぶれを残した。

## 交差点名板の考証

**原版を維持。** 「国分寺本町一丁目 / Kokubunjihoncho 1」の書体・配置に、1999年より後の仕様だと特定できる特徴は見つからなかった。

- 関東地方建設局の[『道路案内標識文字の表示基準（案）』は1986年7月刊](https://ndlsearch.ndl.go.jp/books/R100000002-I000007857994)。[光和産業の年表](https://www.kowa-roadsign.com/20200907153336)では同年からナールとヘルベチカへ順次移行。[1988年1月の『道路標識設置の手引き（東京版）』第6章](https://www.zenhyo-tokyo.com/archives/hsktebikis63.pdf#page=53)に白地の青文字用ナールDBと欧文ヘルベチカ・デミボールドの見本がある。
- 撮影原版の「一」「丁」の丸い線端、欧文の「K」「o」「j」の形、下段の中央揃えを見本と比較。「町」は[同書の資料8](https://www.zenhyo-tokyo.com/archives/hsktebikis63.pdf#page=104)にも作例がある。原寸で和文の高さは約75px、欧文大文字は約39px、板の高さは約195px。大文字が和文の約半分、板高が約2.6倍という当時の寸法例に近い。横方向は長体と撮影角度の影響があり、実寸と書体の製品名までは確定できない。
- [同書の主要地点標識の節](https://www.zenhyo-tokyo.com/archives/hsktebikis63.pdf#page=32)にローマ字併記と丁目を数字で示す例、[設置方式の表](https://www.zenhyo-tokyo.com/archives/hsktebikis63.pdf#page=66)に信号機等への取り付けがある。[2010年の同交差点の別方向からの写真](https://s-ohtsuki.sakura.ne.jp/jr/chuoH2202/DaiKukan02_Mitaka-Kokubunji-Tachikawa/Kukan01_Mitaka-Musashi_Koganei-Kokubunji/Sub2_Higashi_Koganei-Musashi_Koganei-Kokubunji/newpage06-S.html#ch351)は地点の照合に使用。1999年当日の板面、個別の設置年、市名の省略の有無は未確認。

## 車両の参照

- [ホンダの発売資料](https://global.honda/jp/news/1985/4850910t.html)と[当時のカタログ写真](https://global.honda/jp/news/1985/4850910t/image_download.html)から、1985年型M-JW1、フレイム・レッドのGを選んだ。短いボンネット、丸いヘッドライト、黒いバンパーを参照した。
- [赤いGの実車](https://commons.wikimedia.org/wiki/File:1985-1988_Honda_Today_G.jpg)と[白いJW1の装着例](https://ameblo.jp/klaft660/entry-11608230347.html)で前面を確認。赤い実車の写真からプレートの縦辺を前輪直径の約31%と見積もり、グリル脇から下のウインカーにかかる高さに合わせた。[軽自動車検査協会の区分](https://www.keikenkyo.or.jp/information/knowledge/plate_number.html)に合わせて自家用軽貨物の黄地に黒文字を想定。斜めからの見かけの幅は推定で、実在の登録番号は転写していない。
- 実車資料は形状と寸法の参照に限った。車と影、ナンバー周辺はそれぞれ生成した画像の一部を使用。実際の交差点を走行していた車両を特定したものではない。

## 再出力

リポジトリ直下で実行。最初のコマンドは通学路①のマスターを更新する。RCA試写は `outputs/bg1999/previews/` に保存する。

```powershell
node demo/bg1999/route01/build.cjs
node tools/build_backgrounds.cjs --1999
node tools/build_backgrounds.cjs --check
python tools/preview_backgrounds.py "通学路①"
```
