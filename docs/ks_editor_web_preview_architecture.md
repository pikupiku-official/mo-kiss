# ks-editor Webプレビュー移植方針

## Phase 2 判断

`mokiss.jp/dev/ks-editor` は、現在のGitHub ActionsからLolipopへ静的ファイルとPHPを配置する構成である。常駐Pythonプロセス、Pygame、ローカルファイルシステムを前提にすると、共有サーバー上の起動・監視・依存更新が別途必要になる。

そのため、プレビュー用途では `dialogue/` をサーバーへそのまま配置せず、次の境界でブラウザへ移植する。

- KS解析: ブラウザ内JavaScript
- IR相当: `step + actions + text` の小さい中間表現
- 状態遷移: 選択Stepまで先頭から再生する決定的リプレイ
- 描画: Canvas 2D（1440×1080の仮想座標）
- アセット一覧・画像: GitHub Contents API / raw.githubusercontent.comから取得
- 保存: 既存 `api.php` 経由のGitHub Contents API

この方式では、Python側の変更を自動反映することはできない。一方、画像とKSはGitHubの最新 `main` を都度参照し、Webサーバー側にゲーム一式を複製しなくてよい。

## 移植した規則

- `bg`, `bg_show`, `bg_move`
- `chara_show`, `chara_shift`, `chara_move`, `chara_hide`
- `cg_show`, `cg_shift`, `cg_hide`（`MMK_nn_nnn` の差分ID、左右クロップ）
- `fadeout`, `fadein`
- `choice`, `bgm`, `bgmstart`, `bgmstop`, `se`
- ラベル、話者、本文、`scroll-stop`
- 立ち絵レイヤー順: torso → brow → cheek → eye → mouth → effect → accessory
- トルソー番号に応じた `_Fxx_`, `_Exx_`, `_Axx_` パーツ候補フィルタ
- `VIRTUAL_WIDTH=1440`, `VIRTUAL_HEIGHT=1080`
- 背景を1440×1080へ変形後、Python版と同じズーム・オフセット制限で描画
- CGを画面高へ合わせて中央配置し、左右をクロップ。CG表示中は立ち絵を描画しない
- `ui.text-box.png`, `ui.auto.png`, `ui.skip.png` の実画像とRGB乗算色 `(40, 83, 120)`
- 端末の MS Gothic（ＭＳ ゴシック）を使用。未導入の場合はブラウザの等幅フォントを使用
- 本文20文字×最大3行、固定文字グリッド、69px行間、2px文字間、1.05倍横伸長、2分の1縮小再拡大、6px影
- 女性話者色 `(255, 200, 255)`、行単位の `[female]` 指定、1・2文字名の均等配置
- `{本文|よみ}` ルビ、`{boten:本文}` 傍点
- 日付・時間帯表示と選択肢の最大3列レイアウト

## 意図的に簡略化した点

- プレビューは編集確認用の静止状態であり、文字送り、フェード、移動、瞬きの時間アニメーションは選択Step時点の最終状態を表示する。
- BGM/SEは再生せず、状態だけ解釈する。
- `if`、フラグ、イベント解放は描画状態へ影響させない。
- Python版のセーブ、バックログ、通知、日付、ゲーム進行管理はエディタプレビューの責務外とする。

## 配置

- `tools/dev/ks-editor/preview_engine.js`: パーサー、状態リプレイ、アセット解決、Canvas描画
- `tools/dev/ks-editor/index.html`: プレビューUI、Step連動、立ち絵パーツ選択
- `.github/workflows/deploy-ks-editor.yml`: `tools/dev/` を同期する既存処理により自動配置

## オフライン編集とAndroid版

Web版はService WorkerとIndexedDBを使い、次の状態を端末へ保持する。

- `files`: GitHubから取得したディレクトリ一覧・KS本文
- `drafts`: 編集中本文と基準SHA
- `outbox`: GitHubへ送信待ちの保存・削除操作
- `meta`: 全データ同期の最終状態

KS本文の編集は入力後すぐに下書きへ退避し、保存APIへ到達できない場合は
`outbox`へ積む。同一KSに対する未送信の保存は最新内容へ集約する。
オンライン復帰後はキューを直列処理し、GitHub側の409競合は上書きせず保持する。

`tools/dev/ks-editor/android-shell/` は同じWeb UIをCapacitorでAndroidへ包むためのシェルである。
`build-android.ps1` はKS、画像、音声、フォント、動画をAPK用Web資産へコピーし、
`offline-manifest.json`を生成する。Android版ではアプリ内の同梱データを初期値とし、
オンライン時はGitHubの最新データを参照する。APK本体のUI更新はAPK再配布、
KS・アセット更新はGitHub同期で行う。
