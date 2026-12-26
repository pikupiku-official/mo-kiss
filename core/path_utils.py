"""
パス管理ユーティリティ

全モジュールで統一されたパス取得を提供します。
クロスプラットフォーム対応（Windows、macOS、Linux）
"""

import os
import sys


TITLE_IMAGE_PATH = "images/UI/title.png"


def get_current_state_dir(project_root=None):
    """Separate launch profiles can share assets without sharing progress."""
    profile = os.environ.get("MOKISS_PROFILE_ROOT")
    if profile:
        return os.path.join(os.path.abspath(profile), "current_state")
    return os.path.join(project_root or get_project_root(), "data", "current_state")


def get_story_flags_path():
    if os.environ.get("MOKISS_PROFILE_ROOT"):
        return os.path.join(get_current_state_dir(), "story_flags.json")
    return os.path.join("events", "story_flags.json")


def get_project_root():
    """
    プロジェクトルートディレクトリを取得

    開発時: path_utils.py の場所（プロジェクトルート）を返す。
    PyInstaller 等でパッケージ化時: .exe のあるディレクトリを返す。

    Returns:
        str: プロジェクトルートの絶対パス
    """
    if getattr(sys, 'frozen', False):
        # PyInstaller / cx_Freeze 等でパッケージ化されている場合
        # sys.executable = .exe のフルパス → その横に assets がある
        return os.path.dirname(os.path.abspath(sys.executable))
    # 開発時: path_utils.py は core/ 直下にある → その親がプロジェクトルート
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def game_font_path():
    """The same font ships with the game on every platform."""
    return get_resource_path("fonts", "MokissGothic.ttc")


def game_font_family():
    """Register the bundled face once per running Qt application."""
    from PyQt5.QtGui import QFontDatabase, QGuiApplication
    app = QGuiApplication.instance()
    if app is None:
        return "Mokiss Gothic"
    if not hasattr(app, "_mokiss_font_family"):
        font_id = QFontDatabase.addApplicationFont(game_font_path())
        families = QFontDatabase.applicationFontFamilies(font_id)
        if "Mokiss Gothic" not in families:
            raise RuntimeError(f"Cannot load {game_font_path()}")
        app._mokiss_font_family = "Mokiss Gothic"
    return app._mokiss_font_family


def get_resource_path(resource_type, filename):
    """
    リソースファイルの絶対パスを取得

    Args:
        resource_type (str): リソースタイプ（"images", "sounds", "events"など）
        filename (str): ファイル名

    Returns:
        str: リソースファイルの絶対パス
    """
    project_root = get_project_root()
    resource_path = os.path.join(project_root, resource_type, filename)
    return os.path.abspath(resource_path)


def ensure_directory_exists(directory_path):
    """
    ディレクトリが存在しない場合は作成

    Args:
        directory_path (str): ディレクトリパス
    """
    os.makedirs(directory_path, exist_ok=True)


# クロスプラットフォーム対応のための定数
IS_WINDOWS = sys.platform.startswith('win')
IS_MACOS = sys.platform == 'darwin'
IS_LINUX = sys.platform.startswith('linux')


if __name__ == "__main__":
    # テスト実行
    print(f"プロジェクトルート: {get_project_root()}")
    print(f"フォントパス例: {game_font_path()}")
    print(f"画像パス例: {get_resource_path('images', 'title.png')}")
    print(f"OS: Windows={IS_WINDOWS}, macOS={IS_MACOS}, Linux={IS_LINUX}")
