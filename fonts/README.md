# Mokiss Gothic

ゲームとデスクトップ版エディタには MokissGothic.ttc、MokissDate.ttf と MokissGothic-OFL.txt を一緒に配布する。フォントのインストールは不要。

Mokiss Gothic と Mokiss Kappa は BIZ UDGothic Regular を基に、次のビットマップを追加して改名した派生フォント。SIL Open Font License 1.1 で配布する。原著作権表示とライセンス全文は [MokissGothic-OFL.txt](MokissGothic-OFL.txt) を参照。

- 設定の「本文書体」で会話・独白・履歴の表示済み本文も切り替わる。初期値は「ゴシック」（Ayu、独白18px、会話・履歴20px）。「明朝風」（Kappa）を選ぶと独白を含め2番目の書体に収録したJFドットKappa20（狩野宏樹氏・永尾制一氏）を使用する。
- 標準書体の18・20px は自家製フォント工房の JFドットAyuゴシック（After X-TT Project）
- 12・14・16px は同工房の JFドット東雲ゴシック（The Electronic Font Open Laboratory）
- 上記のサイズにない字形とその他のサイズは BIZ UDGothic の輪郭を使用する。描画環境によって埋め込みビットマップが使われない場合もある。

[JFドットの配布元とライセンス一覧](http://jikasei.me/font/jf-dotfont/) では上記6種はパブリックドメイン。ＭＳ ゴシックのデータは含まない。

## 日付カード

Mokiss Date は[KHドット日比谷32](http://jikasei.me/font/kh-dotfont/) の数字とスラッシュだけを収録した派生書体。Copyright (c) Keitarou Hiraki, Font Silo. 1990-2015。SIL Open Font License 1.1。再生成時は [KHドット配布版](https://ftp.iij.ad.jp/pub/osdn.jp/users/8/8546/khdotfont-20150527.zip) の KH-Dot-Hibiya-32.ttf も入力フォルダに置く。

## Web版

Webエディタとスマホ用KSビューアは標準書体のみを変換した tools/dev/ks-editor/MokissGothic.woff と同じ場所のライセンスを共有する。ゲーム本体にはこのWeb用ファイルは不要。ブラウザによってビットマップの利用やアンチエイリアスが異なる。

## 再生成

Python 3.12、fontTools 4.69.1 で確認。以下のファイルをリポジトリ外の同一フォルダに用意し、プロジェクト直下で python tools/build_mokiss_font.py 入力フォルダ を実行する。通常のプレイには不要。

- [BIZUDGothic-Regular.ttf](https://raw.githubusercontent.com/google/fonts/main/ofl/bizudgothic/BIZUDGothic-Regular.ttf) と [OFL.txt](https://raw.githubusercontent.com/google/fonts/main/ofl/bizudgothic/OFL.txt)。使用したTTFのSHA256は 709fcd41e3209fb765da750472f55ccdf925653e9fa7e1eb007cb65c8f749c75。
- [jfdotfont-20150527.zip](https://ftp.iij.ad.jp/pub/osdn.jp/users/8/8542/jfdotfont-20150527.zip) から JF-Dot-Ayu18.ttf、JF-Dot-Ayu20.ttf、JF-Dot-Kappa20.ttf、JF-Dot-Shinonome12.ttf、JF-Dot-Shinonome14.ttf、JF-Dot-Shinonome16.ttf を展開する。ZIPのSHA256は 8e574faaaa7e27294aec66464aaf427447b2f0ccec8fe00c50e69bbf509f14b1。

