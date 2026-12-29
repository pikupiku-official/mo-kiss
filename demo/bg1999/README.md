# モーキス　1999年背景の技術実証

[index.html](index.html) を開くと、撮影原版と合成結果を同じ条件で比較できます。「左右比較」の境界はスライダーで動きます。RCA 3 は拡大時、RCA 4 は等倍ウィンドウ時の本編のフィルタです。いずれも背景単体の試写です。

国分寺駅構内と通学路③の採用版は [1999年マスター](../../images/BG_1999) と [本編用480p](../../images/BG_1999_480p) に保存しました。このフォルダは制作記録です。ここで試作を再出力しても本編の素材は変わりません。別の写真の作業と採用版の更新は [背景の1999年化](../../docs/背景の1999年化.md) を参照してください。

## 通学路③

[合成マスター](road-1999.png) ／ [生成したGX81の切り抜き](road-insert.png) ／ [RCA 3](road-rca3.png)

- 原版は images/BG/通学路③.JPG。実車写真は車種と形状の参照に限り、道路を含む原版の一部をもとに車を生成しました。車体を均一に拡大縮小し、左に進む車が手前の車線に入るよう平行移動しました。車の影とナンバーは合成時に調整しています。
- [トヨタの仕様表](https://toyota.jp/ucar/catalog/brand-TOYOTA/car-MARK_II/199008/1001175/) と [GX81後期型の実車写真](https://commons.wikimedia.org/wiki/Category:Toyota_Mark_II_Hardtop_Grande_(X80,_facelift))を参照。先従隗始さん撮影のグランデの後ろ姿などを基にしています。細かなグレードの識別、エンブレム、内装までは検証していません。
- [車両用灯器の変遷](https://signal-net.sakura.ne.jp/sig_ago.htm) と [歩行者用灯器の変遷](https://signal-net.sakura.ne.jp/sig_ago_ho.htm) にある1997年の日本信号製を参照し、車両用2基・歩行者用1基を生成。現地の当時のメーカー・型式は未確認です。架空校のバス停は年代を意識した創作で、校名を判読させない設定です。歩道の人物は原版を維持しています。

## 国分寺駅

[合成マスター](station-1999.png) ／ [4扉に修正した車体側面](station-insert.png) ／ [RCA 3](station-rca3.png)

- 原版は images/BG/国分寺駅構内.jpg。モハ200-21とクハ200-13の連結部を手前の柱の裏に置いた想定です。[編成の記録](https://tochiyo-shiryo.hatenablog.com/entry/Tc201-13) と [方向幕の調査](https://www.rzf.jp/jimaku/data/jr/jre/hachioji/x-tota201t.html) では編成番号に異同があり、当日の運用・停車位置は未確認です。
- [201系0番代の形式写真](https://itreni.net/jnrkeishikipage/ec/ec201/jnrec201_0.html) と [中央線の側面写真](https://note.com/chuoline_201/n/n7ec64dd91497) を参考に生成。5扉で出た中間車を4扉に組み直し、車端の行先表示、通風器、冷房装置の位置を調整しました。JRマークのある乗務員室付近は画面外です。写真と同じ向きの乗客やベンチを元に戻し、手元の端末は紙物に差し替えています。車両の細部や自販機の商品は推定を含みます。
- [JR東日本の導入資料](https://www.jreast.co.jp/press/2016/20160402.pdf) に基づきJC16を除去。当時の同じ柱を写した資料は未確認のため、駅名標は仮名と橙帯を残した復元案です。非常停止ボタンの当時の有無は未確認です。

## 再出力

リポジトリ直下から実行します。Chrome、Node.js、Python と本編の Python 依存関係を使います。組み込みの imagegen で作った下絵を保存しており、再出力時に生成サービスや外部写真は使いません。下絵には合成で使わない箇所もあります。確認用の最終版はそれぞれの -1999.png と -rca3.png、-rca4.png です。

```powershell
npm.cmd install --prefix outputs/bg1999 --no-audit --no-fund --ignore-scripts playwright@1.55.0
node demo/bg1999/build.cjs
python demo/bg1999/preview_rca.py
```

build.cjs の末尾に station または road を指定すると、片方だけ再出力します。480p出力は tools/build_backgrounds.cjs の processBackground、RCA出力は core/runtime/composite.py の Composite を使用しています。

## 次の一枚を一度の依頼で仕上げるための指示

> このロケ写真をモーキスの1999年に合わせ、背景の試作と検証まで進めて。原版の構図、人物の位置と向き、道路の線、電線、植栽は固定する。車両や公共物は当時の型式と実物写真を確認し、写真を貼らずに資料として使う。最初に車線、停止位置、車輪の接地点、前後に重なる物を決める。柵や木の影から日差しの向き、影の長さ、輪郭の硬さを読み、差し替える物とその影を同じ指示で生成する。撤去物の影や反射も消す。車は路面に落ちる影、車体下の暗がり、各タイヤの接地を分けて見る。標識は支柱、掲示板、標識板の形が影にも出るようにする。元写真を残せる範囲は戻し、停止線の連続性、柵と影のつながり、人物の向き、文字の崩れ、車種と年代を拡大して点検する。480pと本編RCAで見直し、見つけた不具合は手元で直してから比較版を出して。実証できなかった部分は短く伝えて。

今回の通学路では、前の合成結果に対して車とバス停の影を一緒に生成しました。shadows-study.png の歩道の必要部分だけ露出を合わせて使い、車の投影はその輪郭に沿って原版の路面を暗くしています。生成時に変わった標識の文字や歩行者は取り込んでいません。

## 生成指示の記録

<details><summary>通学路のバス停と車の影</summary>

Edit this exact location photograph. Lock the camera, existing geometry, original resolution ratio 4:3 and every object. The ONLY change is to correct the cast shadows on the asphalt from TWO subjects according to the hard sun coming from the upper right behind the subjects. Keep the exact slender bus stop with small circular head, existing Toyota white GX81 car, position, wheels, paint, Japanese markings, street signals, pedestrian, railings, crossing and tree completely identical. Do not reimagine the scene.
1) At the very bottom of frame, ERASE THE HUGE WIDE RECTANGULAR DARK BAND on the pavement running from bottom left up to the bus stop base, which is the wrong shadow left behind by a removed billboard. Restore the same sunlit speckled grey asphalt there. On this asphalt the slender round-top bus stop should cast a very THIN and LONG continuous shadow starting at its foot (57% across, 84% down) toward bottom LEFT, matching nearby fence and tree shadows. Thin pole shadow, small modest widened rectangle of the timetable half way down the shadow, and a small flattened oval shadow of its circular top near bottom left edge of the photo. Keep fence and tree shadows. The sidewalk should be mostly in bright sunlight here, NOT a solid dark mass.
2) In the near roadway the white Japanese sedan needs a realistic directional shadow on the road. Ground it with a longer, defined dark silhouette of its body projecting left and slightly down towards the curb on the rough asphalt. Shadow starts in contact with the tires, extends to the LEFT of the front wheel and closer to the viewer under the doors, NOT to the right of the trunk. Underbody is darkest, sharp sun-shadow edges match the cast shadow of the green guardrail on the sidewalk. Preserve asphalt and existing road paint detail in shadow. The foreground fence rail and bus pole remain in front. Do not move, resize, reshape or change the car or signs. Do not modify colors, grading, sky, overhead wires, trees or buildings. Natural unretouched real photograph. No graphics or text added.

</details>

<details><summary>GX81</summary>

Only the FIRST photograph is the edit target. This is a locked camera 4:3 crop of a real suburban Tokyo road. Add a single convincing, normally proportioned 1990-1992 Toyota Mark II GX81 facelift Grande four-door pillarless hardtop in factory white, travelling away towards the LEFT down the near lane, WITH THE LEFT SIDE AND REAR VISIBLE. Photos 2 and 3 are the exact very distinctive real E-GX81 Grande facelift viewed from each rear corner. Photo 4 is the factory hubcap reference. Study these to generate a NEW photograph of the same car from a fresh, appropriate viewpoint in photo 1. Do not paste, stretch or mirror the reference photos. Do not copy their surroundings. Use the ordinary unmodified stock car with stock fine-ribbed silver Toyota hubcaps and tires of photo 4, no sport exhaust, NO antenna, no show decorations or stickers. Match the exact GX81 greenhouse with thick white C pillars, thin window trims, gently rounded shoulder, straight thin gray door rub strip, nearly flat trunk lid. Red and amber tail lamps WRAP AROUND both corners and flank the rectangular white Japanese 5-number plate in a recess BETWEEN the taillights, above the white rear bumper. Narrow chrome trim, a very small shield on center of trunk, tiny Grande script left and Toyota MARK II on right of trunk as in photo 2. Avoid modern Toyota oval and avoid a continuous red strip.
Precise placement: car is in middle distance, centered around x=53%, y=57%, occupies about 60% of frame width and 33% height, all wheels and car entirely in frame. The car's nose points LEFT slightly away, rear bumper on the right closer to camera. Put the car in the near lane below the white divider, tire contact near 74% down the photo. Car aligned exactly parallel to road markings, viewed from a pedestrian's normal eye height, visible left side slightly wider than rear face. Retain street perspective and lighting from image 1. Car body shaded pale cool gray along the side, white on top, realistic subtle reflections of trees, driver barely visible through the glass. Match the grain and hard summer shadow precisely, realistic occlusion underneath tires. No showroom look. Do NOT change perspective, road, sidewalk, crossing, handrail, trees or sky. Remove distant parked black minivan and far right cropped white modern car, fill the empty driveway naturally. Preserve framing exactly. No color grade. No extra lettering, borders or collage.

</details>

<details><summary>信号機</summary>

Image 1 is the exact 2:1 photographic edit target. Images 2 and 3 show the 1997 Japanese traffic signal design and the pedestrian traffic light assembly which should be used as the technical references. Retain image 1 framing, lens, EXACT size and placement of both mast arms and the original signal locations, all wires, sky, bus stop, pedestrian, greenery, buildings and roadway. Do not paste the references. Only replace the two suspended horizontal sets of traffic signals and the tiny pedestrian light on right pole. Give BOTH vehicular heads late-1990s Tokyo Nihon Shingo 1997 separate three-module thick cast pale grey aluminum housings with slightly octagonal curved corners, top half curved projecting deep sun hoods, round glass incandescent Fresnel lenses like photo 2. Both signals show only RED on the rightmost of the three, with believable red-orange luminous centers on a darker red glass disk. Left green and middle amber lenses OFF, dark tinted fluted glass, NOT pitch black holes. Horizontally suspended from their existing tubular cantilever arms, aimed obliquely down the road towards approaching traffic on the viewer's right, seen somewhat from beneath exactly matching existing perspective. NOT front-on to the viewer, NOT vertical, no giant size. Restore the small pedestrian signal to period Japanese square incandescent design with incandescent green walking man lit below a dark maroon upper standing figure and a sunshade on each section, see photo 3. Preserve existing pole location, same scale, no text added. Backlit morning sunlight striking the top of the metal housings while the front is shaded. This must be a faithful photographic location edit. Do not alter the rest of image one; full-bleed image, no borders or collage.

</details>

<details><summary>201系</summary>

Create a photographic VFX clean plate for a Japanese period production. Widescreen 3:1 landscape. Image 1 is the exact locked straight-on camera view at Kokubunji station. Replace the train and temporarily REMOVE ALL foreground people, benches, pillars including the large white post, and vending machines completely to give an unobstructed photographic view of the TRAIN BEHIND THEM. These will be restored separately by the compositor. Keep the roof canopy and pavement/railway underneath. Same point of view, same apparent train size. The train runs across entire width continuing beyond both left and right boundaries, parallel to the image plane. The photograph must be perfectly broadside and level with vertical doors, ZERO visible front, ZERO visible cab. No receding angle. NO TEXT overlays.
The train is a Japanese JNR 201 series Chuo rapid EMU in June 1999. Photos 2 and 3 are tech references of the actual intermediate car. Closely follow the SIZE, NUMBER and SPACING of the 201 series windows and the very distinctive proportion of vast plain painted metal below the windows. Photo 4 shows the driving end, which must be entirely OUTSIDE frame. No JR mark anywhere in this photo because it is only next to the cab. Not a modern silver train. Normal slightly used, continuous solid deep rich orange vermilion steel body, painted orange double doors, rounded shallow grey roof with several dark squat box ventilators and one large metallic air conditioner, subtle rain streaks and slightly wavy panel reflections. Direction blind is a very small white inset just above an END window near the coupling. No modern electronic indicators. No prominent writing. 
The scene shows about 1.35 car lengths: one 20 metre intermediate car followed by a portion of the next on right. Dark accordion joint at 69% across, near where white post was. Door centres at about 5%,23%,41%,59%,79%,97% across image, all double sliding doors, low threshold at platform level. Two narrow rounded tall windows in each door, small dark rubber-edged narrow vertical pocket windows immediately beside every pair of doors as clearly visible in reference 2. One pair of broad rectangular two-tier aluminum sash windows between each pair of narrow pocket windows. Main window HEIGHT ONLY 40 percent OF CAR BODY HEIGHT. Single smaller sash window at each car end. Top of doors HIGHER than passenger windows, pockets same height as door glass. Thin metal sills. Dark reflective windows with dim interior, white hanging strap handles and a few subtle shadowy passengers INSIDE train. 
Do not copy any of the reference photographs, synthesize a new realistic view consistent with 1. Train sides are in the deep open shade of the platform canopy, so a moderately dark burnt orange with soft reflections. Late morning sunlight catches top surface of AC. Ordinary true-color documentary photography, no grunge effect or film filter. No people, columns, posts, railings or clutter obstructing train. Train fills a horizontal band around the vertical middle, not the entire image height. Keep both roof and platform edge in frame.

</details>

<details><summary>柱・自販機用の初期下絵</summary>

Edit the actual attached candid photograph of Kokubunji station in Tokyo as an archival photorealistic reconstruction for June 1999. Maintain EXACT original full 4:3 framing, horizontal geometry, beam and platform positions, sun/shadow boundaries, lens, plain natural colors and focus. This is an edit of only a few regions, preserve the rest. Do not move or crop the big off-white post two thirds across the view. Keep metal roof, walkway, sleepers, upper building, platform tile texture unchanged.
The silver orange-striped modern train on the opposite platform must be replaced by the BROADSIDE of the original Japanese JNR 201 series Chuo Line commuter EMU, all solid orange vermilion no stripes from sill to gutter, silver-gray curved roof, central box air conditioner and small ventilators. Straight-on view of middle of train, no cab front. Four double sliding orange doors per 20m car. Each door leaf has a narrow vertical round-corner rectangular dark window. Between doorways are a narrow door pocket window, two large adjacent square horizontally subdivided sash windows with thin aluminum frames, then a narrow window. Grey shaded platform light, train dark in shade, upper roof sunlit. No digital signs or modern numbers. Keep train BEHIND waiting people.
Keep approximately the same thirty Japanese people of mixed genders in the same clusters and scale on the opposite platform, same bench where it is. Only replace clothing and gestures with authentic commuter fashions, short sleeve white tucked shirts, dark pleated trousers, summer skirts, muted navy school uniforms, briefcases, black leather shoes and 1990s hair. No smartphone anywhere. One folded newspaper, people chatting and waiting with hands down. Ordinary candid commuters. At far left replace the yellow vending machine with a red and white late-90s Coca-Cola can vending machine.
On both white pillars preserve the original vertical black Japanese lettering こくぶんじ with orange block above, remove the tiny JC16 box AND translations below name, white instead. Remove the modern STOP signs and yellow buttons, restore weathered paint. Remove the red boarding sticker on the tiled floor near bottom left and restore plain tiles. No added text, no border, no film filter, no sepia, no illustrations, no compositional changes.

</details>

<details><summary>バス停・遠景用の初期下絵</summary>

Edit this original 4:3 photograph of a street in Kokubunji, Tokyo. Preserve the exact photo, lens, crop and strong contrast, deep shadows and blue sky. Same framing and place, early summer 1999. No filter. Selective edits only. Maintain ALL overhead wires, same trees, houses, white wall and dark green pedestrian guardrail, same curb, same photographic lighting, same horizontal road markings and no pedestrians added.
1. On the right of the frame add one extremely accurate stock Japanese white 1990 Toyota Mark II Grande Twin Cam 24 hardtop E-GX81 (X80 series facelifed model, factory non-modified), in near lane to the right of bus stop approaching the crosswalk, facing into the distance toward LEFT, showing REAR and left flank from behind in three-quarter view. Medium distance with natural size about 23 percent of frame width. Entire car inside the frame from x=67 to 91%, back right of frame, nose left and away, just before the pedestrian crossing. Correct late GX81 4-door pillarless low boxy long trunk hardtop silhouette, original factory silver wheels, black horizontal rubbing strip, low flat trunk, flat rectangular period red tail lamp strip with dark center garnish across the trunk between lamps and plate below, no spoiler, small plain Japanese registration plate. Subtle cool shadow, believable road contact, daylight from back right, car largely in shade, no shiny CGI. The car is secondary to the original street photo. Remove all modern far parked minivans, restore driveways and greenery behind them.
2. The foreground KEIO bus stop stays in exactly the same position, with same shadow. Replace the modern timetable box with a worn authentic late 1990s suburban Keio bus stop pole, a cream painted metal mast, ROUND white disk with a deep blue rim and horizontal band and an indistinct small Japanese stop name, slightly oblique at same perspective as source, faded narrow rectangular paper timetable holder attached below. Name is deliberately too small and backlit to decipher. No legible school name, no English, no QR, no digital board. Remove paper tied to sapling. 
3. Retain old deep metal visors on both horizontal traffic lights. Replace LED pedestrian crossing light with a 1990s Japanese two-lens incandescent pedestrian light in same place. Remove the single young man waiting at the left, as a game character will stand here. No new people. Do not change road layout, paint, trees, shadow angles or sun. No vintage color grading.

</details>
