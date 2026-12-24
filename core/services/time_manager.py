import json
import os
from datetime import date
from core.path_utils import get_current_state_dir


WEEKDAY_NAMES = ["月", "火", "水", "木", "金", "土", "日"]


def to_zenkaku(value):
    """半角数字と括弧を全角に変換する。"""
    table = str.maketrans({
        "0": "０",
        "1": "１",
        "2": "２",
        "3": "３",
        "4": "４",
        "5": "５",
        "6": "６",
        "7": "７",
        "8": "８",
        "9": "９",
        "(": "（",
        ")": "）",
    })
    return str(value).translate(table)


def format_game_date(year, month, day, weekday):
    """指定されたゲーム内日付を画面表示形式へ変換する。"""
    era_year = year - 1988
    return (
        f"平成{to_zenkaku(era_year)}年（{to_zenkaku(year)}年）"
        f"{to_zenkaku(month)}月{to_zenkaku(day)}日（{WEEKDAY_NAMES[weekday]}）"
    )


def format_game_datetime(year, month, day, weekday, period):
    return f"{format_game_date(year, month, day, weekday)}{period}"

class TimeManager:
    """予定の日付とイベント開始時刻を保存する。"""
    
    def __init__(self, debug=False):
        self.debug = debug
        self.data_file = os.path.join(get_current_state_dir(), "time_state.json")
        
        
        # デフォルト値
        self.current_year = 1999
        self.current_month = 6
        self.current_day = 6
        self.current_weekday = 6  # 日曜日
        self.current_period = ""
        
        # データ読み込み
        self.load_time_state()
    
    def load_time_state(self):
        """時間状態をファイルから読み込み"""
        try:
            if os.path.exists(self.data_file):
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.current_year = data.get('year', 1999)
                    self.current_month = data.get('month', 5)
                    self.current_day = data.get('day', 31)
                    self.current_weekday = data.get('weekday', 0)
                    self.current_period = data.get('period', '')
                print(f"[TIME] 時間状態読み込み: {self.get_date_string()} {self.current_period}")
            else:
                print(f"[TIME] デフォルト時間で初期化: {self.get_date_string()} {self.current_period}")
        except Exception as e:
            print(f"[TIME] 読み込みエラー: {e}")
    
    def save_time_state(self):
        """時間状態をファイルに保存"""
        try:
            data = {
                'year': self.current_year,
                'month': self.current_month,
                'day': self.current_day,
                'weekday': self.current_weekday,
                'period': self.current_period
            }
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"[TIME] 時間状態保存: {self.get_date_string()} {self.current_period}")
        except Exception as e:
            print(f"[TIME] 保存エラー: {e}")
    
    def set_game_date(self, game_date: date):
        """Set a calendar day at the start of its schedule."""
        self.current_year, self.current_month, self.current_day = (
            game_date.year, game_date.month, game_date.day
        )
        self.current_weekday = game_date.weekday()
        self.current_period = ""
        self.save_time_state()
    
    def _to_zenkaku(self, value):
        """半角数字と括弧を全角に変換する"""
        return to_zenkaku(value)
    
    def get_date_string(self):
        """日付文字列を取得"""
        return format_game_date(
            self.current_year,
            self.current_month,
            self.current_day,
            self.current_weekday,
        )
    
    def get_full_time_string(self):
        """完全な時間文字列を取得"""
        return f"{self.get_date_string()}{self.current_period}"
    
    def get_time_state(self):
        """時間状態を辞書で取得"""
        return {
            'year': self.current_year,
            'month': self.current_month,
            'day': self.current_day,
            'weekday': self.current_weekday,
            'period': self.current_period,
            'date_string': self.get_date_string(),
            'full_string': self.get_full_time_string()
        }

# グローバルインスタンス
_time_manager = None

def get_time_manager():
    """TimeManagerのグローバルインスタンスを取得"""
    global _time_manager
    if _time_manager is None:
        _time_manager = TimeManager()
    return _time_manager

def reload_time_manager():
    """TimeManagerを再読み込み（セーブ/ロード後に使用）"""
    global _time_manager
    _time_manager = TimeManager()
    return _time_manager

def init_time_manager():
    """TimeManagerを初期化"""
    global _time_manager
    _time_manager = TimeManager()
    return _time_manager
