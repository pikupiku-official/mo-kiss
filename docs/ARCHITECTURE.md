# モーキスの本編

Windows では Python 3.12 で `python -m pip install -r requirements.txt` を実行し、プロジェクト直下で `python main.py` を起動する。イベント編集は `python event_editor.py` から行う。

## 一日の進行

1. タイトルから「はじめから」を選び、名前を確定すると、最初の固定日の予定を開く。
2. 固定日は指定された順で再生する。通常日は、開催期間・解放状態・完了履歴から候補を出す。必須イベントは選択肢に出さず「何かが起こりそうだ・・・」と予告する。
3. 開始時に当日の再生順を確定する。各 KS が終了すると完了履歴を記録し、次の KS へ進む。予定が尽きたら翌日を開く。空の日も一日ずつ進む。

| ファイル | 役割 |
|---|---|
| `main.py` | 画面の初期化と接続 |
| `core/flow/game_flow.py` | 入力結果と会話終了に応じた画面遷移 |
| `core/flow/day_flow.py` | 予定の検証、候補の抽出、再生順と現在位置の管理 |
| `core/flow/event_progress.py` | イベントの実行日時・回数と有効フラグ |
| `core/flow/session_flow.py` | 保存内容の検証と画面の復元 |
| `core/ui/day_schedule.py` | 日付と予定選択の表示 |
| `dialogue/` | KS の解析、会話・選択肢・演出とバックログ |

## 脚本と予定

`events/events.csv` は脚本の登録情報、`events/day_schedule.json` は本編の予定を持つ。固定日は 1999 年 6 月 6 日の E000 と 7 日の E001。通常日の予定はまだ空。解放された脚本も、予定に登録するまで自動では再生されない。

[ゲームループの仕様](ゲームループ設計案.md) と [エディタの予定編集](event_editor_spec.md) を参照。

## セーブと旧版

日付画面と会話中は F6 または Esc から保存できる。保存形式はバージョン 2。予定選択中はチェック状態、会話中は確定した予定と再生位置・会話の状態を保存する。旧形式のスロットは読み込みと上書きの対象外。

初期値は `data/templates/` に置く。プレイ中の状態は `data/current_state/`、手動セーブは `data/save/` に保存し、どちらも Git の管理外とする。テスト時は環境変数 `MOKISS_PROFILE_ROOT` で別の保存先を指定できる。

旧版は `legacy` ブランチと保存タグ `legacy-20261224` に保管している。旧版にはセーブファイルも含まれるので、検証するときは別の作業フォルダを使う。

```powershell
git worktree add --detach ../mo-kiss-legacy legacy-20261224
```
