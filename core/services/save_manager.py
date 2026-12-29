import os
import shutil
import json
import csv
import tempfile
from datetime import date, datetime
from typing import Any, List, Dict, Optional
from core.path_utils import get_project_root, get_current_state_dir
from core.services.time_manager import to_zenkaku

class SaveManager:
    """セーブ・ロード管理システム"""
    
    def __init__(self, project_root: str = None):
        self.project_root = project_root or get_project_root()
        self.current_state_dir = get_current_state_dir(self.project_root)
        self.save_dir = os.path.join(
            os.environ.get("MOKISS_PROFILE_ROOT") or os.path.join(self.project_root, "data"),
            "save",
        )
        self.templates_dir = os.path.join(self.project_root, "data", "templates")
        
        # 状態ファイルの定義
        self.state_files = [
            "completed_events.csv",
            "time_state.json", 
            "player_name.json",
            "dialogue_state.json",
            "resume_state.json",
            "story_flags.json",
        ]
        
        # ディレクトリが存在しない場合は作成
        os.makedirs(self.current_state_dir, exist_ok=True)
        os.makedirs(self.save_dir, exist_ok=True)
        os.makedirs(self.templates_dir, exist_ok=True)
    
    def get_save_slots(self) -> List[Dict]:
        """利用可能なセーブスロット情報を取得"""
        save_slots = []
        
        for i in range(1, 11):  # セーブスロット1-10
            slot_name = f"saveslot_{i:02d}"
            slot_path = os.path.join(self.save_dir, slot_name)
            
            slot_info = {
                "slot_number": i,
                "slot_name": slot_name,
                "path": slot_path,
                "exists": os.path.exists(slot_path),
                "save_time": None,
                "description": None
            }
            
            # セーブファイルが存在する場合は詳細情報を取得
            if slot_info["exists"]:
                try:
                    # time_state.jsonから時間情報を取得
                    time_state_path = os.path.join(slot_path, "time_state.json")
                    if os.path.exists(time_state_path):
                        with open(time_state_path, 'r', encoding='utf-8') as f:
                            time_state = json.load(f)
                            slot_info["description"] = (
                                f"{to_zenkaku(time_state['year'])}年"
                                f"{to_zenkaku(time_state['month'])}月"
                                f"{to_zenkaku(time_state['day'])}日 "
                                f"{time_state['period']}"
                            )
                    
                    # フォルダの更新時刻を取得
                    slot_info["save_time"] = datetime.fromtimestamp(os.path.getmtime(slot_path))
                    
                except Exception as e:
                    print(f"セーブスロット{i}の情報取得エラー: {e}")
            
            save_slots.append(slot_info)
        
        return save_slots
    
    def has_save(self, slot_name: str) -> bool:
        """指定されたスロットにセーブデータが存在するかチェック"""
        if slot_name.startswith('saveslot_'):
            slot_path = os.path.join(self.save_dir, slot_name)
            return os.path.exists(slot_path)
        return False
    
    def get_save_metadata(self, slot_name: str) -> Dict:
        """指定されたスロットのメタデータを取得"""
        metadata = {}
        if slot_name.startswith('saveslot_'):
            slot_path = os.path.join(self.save_dir, slot_name)
            if os.path.exists(slot_path):
                try:
                    # player_name.jsonからプレイヤー名を取得
                    player_name_path = os.path.join(slot_path, "player_name.json")
                    if os.path.exists(player_name_path):
                        with open(player_name_path, 'r', encoding='utf-8') as f:
                            player_data = json.load(f)
                            surname = player_data.get('surname', '')
                            name = player_data.get('name', '')
                            metadata['player_name'] = f"{surname} {name}".strip()
                    
                    # time_state.jsonから時間情報を取得
                    time_state_path = os.path.join(slot_path, "time_state.json")
                    if os.path.exists(time_state_path):
                        with open(time_state_path, 'r', encoding='utf-8') as f:
                            time_state = json.load(f)
                            era_year = int(time_state['year']) - 1988
                            weekday_names = ["月", "火", "水", "木", "金", "土", "日"]
                            weekday = weekday_names[int(time_state.get('weekday', 0))]
                            metadata['game_year'] = f"平成{to_zenkaku(era_year)}年"
                            metadata['game_date_period'] = (
                                f"{to_zenkaku(time_state['month'])}月"
                                f"{to_zenkaku(time_state['day'])}日（{weekday}） "
                                f"{time_state['period']}"
                            )
                            metadata['game_time'] = (
                                f"{metadata['game_year']} "
                                f"{metadata['game_date_period']}"
                            )
                    
                    # セーブ日時
                    save_time = datetime.fromtimestamp(os.path.getmtime(slot_path))
                    metadata['save_date'] = to_zenkaku(
                        save_time.strftime('%Y年%m月%d日 %H:%M')
                    )
                    
                except Exception as e:
                    print(f"メタデータ取得エラー ({slot_name}): {e}")
        
        return metadata
    
    def write_resume_state(self, state: Dict[str, Any]) -> bool:
        """Stage the semantic scene snapshot copied into the next save."""
        try:
            path = os.path.join(self.current_state_dir, "resume_state.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2)
            return True
        except Exception as error:
            print(f"[SAVE] resume_state.json write failed: {error}")
            return False

    def get_resume_state(self, slot_name=None) -> Dict[str, Any]:
        """Read the currently loaded semantic scene snapshot."""
        directory = self.current_state_dir if slot_name is None else os.path.join(self.save_dir, slot_name)
        path = os.path.join(directory, "resume_state.json")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                state = json.load(handle)
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def validate_slot_files(self, slot_name, version):
        """Inspect a manual slot without modifying the live game or requiring a thumbnail."""
        directory = os.path.join(self.save_dir, slot_name)
        for filename in self.state_files:
            path = os.path.join(directory, filename)
            if not os.path.isfile(path):
                raise FileNotFoundError(path)
            if filename.endswith(".json") and filename not in ("resume_state.json", "time_state.json"):
                with open(path, encoding="utf-8") as handle:
                    json.load(handle)
        self._validate_schedule_files(directory, version)

    def save_game(self, slot_name: str, thumbnail_surface=None, *, required_resume_version=None) -> bool:
        """現在のゲーム状態を指定スロット名に保存"""
        from core.ui.loading_screen import refresh_loading_window
        try:
            slot_path = os.path.join(self.save_dir, slot_name)
            with tempfile.TemporaryDirectory(prefix=".mokiss-save-", dir=self.save_dir) as work:
                prepared = os.path.join(work, "slot")
                os.mkdir(prepared)
                for filename in self.state_files:
                    refresh_loading_window()
                    source = os.path.join(self.current_state_dir, filename)
                    if required_resume_version is not None or os.path.exists(source):
                        shutil.copy2(source, os.path.join(prepared, filename))
                self._stage_thumbnail(prepared, thumbnail_surface)
                if required_resume_version is not None:
                    self._validate_schedule_files(prepared, required_resume_version)
                    if self.has_save(slot_name) and self.get_resume_state(slot_name).get("version") != required_resume_version:
                        raise ValueError("旧形式のセーブデータは上書きできません")
                self._replace_state_directory(prepared, slot_path)
            print(f"✅ ゲームを{slot_name}に保存しました")
            return True
            
        except Exception as e:
            print(f"❌ セーブエラー ({slot_name}): {e}")
            return False
    
    def load_game(self, slot_name: str, *, required_resume_version=None) -> bool:
        """指定スロット名からゲーム状態を読み込み"""
        from core.ui.loading_screen import refresh_loading_window
        try:
            slot_path = os.path.join(self.save_dir, slot_name)
            
            if not os.path.exists(slot_path):
                print(f"❌ {slot_name}にセーブデータがありません")
                return False
            if required_resume_version is not None:
                parent = os.path.dirname(self.current_state_dir)
                with tempfile.TemporaryDirectory(prefix=".mokiss-load-", dir=parent) as work:
                    prepared = os.path.join(work, "state")
                    os.mkdir(prepared)
                    for filename in self.state_files:
                        refresh_loading_window()
                        shutil.copy2(os.path.join(slot_path, filename), os.path.join(prepared, filename))
                    self._validate_schedule_files(prepared, required_resume_version)
                    self._merge_completed_event_defaults(prepared)
                    self._replace_state_directory(prepared, self.current_state_dir)
                self._reload_managers()
                print(f"✅ {slot_name}からゲームを読み込みました")
                return True
            
            # セーブスロットの各ファイルをcurrent_stateにコピー
            for filename in self.state_files:
                src_path = os.path.join(slot_path, filename)
                dst_path = os.path.join(self.current_state_dir, filename)
                
                if os.path.exists(src_path):
                    shutil.copy2(src_path, dst_path)
                    print(f"[LOAD] {slot_name} -> {filename}")
                else:
                    print(f"[LOAD] 警告: {filename}が{slot_name}にありません")

            self._merge_completed_event_defaults()
            
            # マネージャーを再読み込み
            self._reload_managers()
            
            print(f"✅ {slot_name}からゲームを読み込みました")
            return True
            
        except Exception as e:
            print(f"❌ ロードエラー ({slot_name}): {e}")
            return False

    @staticmethod
    def _stage_thumbnail(directory: str, thumbnail_surface):
        try:
            import pygame
            screen = thumbnail_surface if thumbnail_surface is not None else pygame.display.get_surface()
            if screen is not None:
                thumbnail = pygame.transform.scale(screen, (320, 240))
                pygame.image.save(thumbnail, os.path.join(directory, "thumbnail.png"))
        except Exception as exc:
            print(f"[SAVE] サムネイル保存スキップ: {exc}")

    @staticmethod
    def _validate_schedule_files(directory: str, version: int):
        with open(os.path.join(directory, "resume_state.json"), encoding="utf-8") as handle:
            snapshot = json.load(handle)
        if snapshot["version"] != version:
            raise ValueError("セーブの形式が本編に対応していません")
        with open(os.path.join(directory, "time_state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        game_date = date(state["year"], state["month"], state["day"])
        if game_date.isoformat() != snapshot["day"]["date"]:
            raise ValueError("セーブデータの日付が予定と一致しません")

    @staticmethod
    def _replace_state_directory(prepared: str, target: str):
        backup_dir = tempfile.mkdtemp(prefix=".mokiss-previous-", dir=os.path.dirname(target))
        backup = os.path.join(backup_dir, "state")
        old_moved = False
        try:
            if os.path.exists(target):
                os.replace(target, backup)
                old_moved = True
            try:
                os.replace(prepared, target)
            except OSError:
                if old_moved:
                    os.replace(backup, target)
                    old_moved = False
                raise
            old_moved = False
        finally:
            if old_moved:
                print(f"[SAVE] 保存済みデータの退避先: {backup}")
            else:
                shutil.rmtree(backup_dir, ignore_errors=True)
    
    
    
    def delete_save(self, slot_name: str) -> bool:
        """指定スロットのセーブデータを削除"""
        try:
            slot_path = os.path.join(self.save_dir, slot_name)
            
            if os.path.exists(slot_path):
                shutil.rmtree(slot_path)
                print(f"✅ {slot_name}のセーブデータを削除しました")
                return True
            else:
                print(f"❌ {slot_name}にセーブデータがありません")
                return False
                
        except Exception as e:
            print(f"❌ 削除エラー ({slot_name}): {e}")
            return False
    
    def reset_current_state(self) -> bool:
        """current_stateを初期状態にリセット"""
        try:
            # current_stateの各ファイルをテンプレートから復元
            template_mapping = {
                "completed_events.csv": "completed_events_template.csv",
                "time_state.json": "time_state_template.json",
                "player_name.json": "player_name_template.json",
                "dialogue_state.json": "dialogue_state_template.json",
                "resume_state.json": "resume_state_template.json",
                "story_flags.json": "story_flags_template.json",
            }
            
            for current_name, template_name in template_mapping.items():
                template_path = os.path.join(self.templates_dir, template_name)
                current_path = os.path.join(self.current_state_dir, current_name)
                
                if os.path.exists(template_path):
                    shutil.copy2(template_path, current_path)
                    print(f"[RESET] {current_name}を初期化")
                else:
                    print(f"[RESET] 警告: テンプレート{template_name}が見つかりません")
            
            # マネージャーを再読み込み
            self._reload_managers()
            
            print("✅ ゲーム状態を初期化しました")
            return True
            
        except Exception as e:
            print(f"❌ 初期化エラー: {e}")
            return False
    
    def backup_current_state(self, backup_name: str = None) -> bool:
        """current_stateをバックアップ"""
        try:
            if not backup_name:
                backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            backup_path = os.path.join(self.save_dir, backup_name)
            shutil.copytree(self.current_state_dir, backup_path)
            print(f"✅ バックアップを作成しました: {backup_name}")
            return True
            
        except Exception as e:
            print(f"❌ バックアップエラー: {e}")
            return False
    
    def _reload_managers(self):
        """全マネージャーを再読み込み（セーブ/ロード後に使用）"""
        try:
            # TimeManagerを再読み込み
            from .time_manager import reload_time_manager
            reload_time_manager()
            print("[RELOAD] TimeManager再読み込み完了")
            
            # NameManagerを再読み込み（グローバルインスタンスを再初期化）
            from dialogue.name_manager import NameManager
            import dialogue.name_manager as nm
            nm._name_manager = NameManager()
            print("[RELOAD] NameManager再読み込み完了")

            
        except Exception as e:
            print(f"[RELOAD] マネージャー再読み込みエラー: {e}")

    def _merge_completed_event_defaults(self, state_directory=None):
        """Add newly authored event rows to older saves without changing progress."""
        current_path = os.path.join(state_directory or self.current_state_dir, "completed_events.csv")
        template_path = os.path.join(
            self.templates_dir, "completed_events_template.csv"
        )
        if not os.path.exists(current_path) or not os.path.exists(template_path):
            return
        with open(current_path, "r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        existing_ids = {row.get("イベントID") for row in rows}
        added = 0
        with open(template_path, "r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                event_id = row.get("イベントID")
                if not event_id or event_id in existing_ids:
                    continue
                rows.append(row)
                existing_ids.add(event_id)
                added += 1
        if not added:
            return
        fieldnames = ["イベントID", "実行日時", "実行回数", "有効フラグ"]
        with open(current_path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"[LOAD] 新規イベント定義を{added}件追加")

# グローバルインスタンス
_save_manager = None

def get_save_manager():
    """SaveManagerのグローバルインスタンスを取得"""
    global _save_manager
    if _save_manager is None:
        _save_manager = SaveManager()
    return _save_manager
