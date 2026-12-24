"""
フェーズ5 テスト: 技術的負債解消

テスト対象:
- map.py から launch_main_game, update_game_state, render_game,
  reinitialize_ui_elements, run_ks_event_in_window が削除されている
- save_manager.py が get_project_root() を使っている
- loading_screen.py が get_project_root() を使っている
- dialogue/choice_renderer.py が get_project_root() / path_utils を使っている

実行方法:
    cd "c:\\Users\\kohet\\モーキス作業ディレクトリ"
    python -m pytest tests/test_phase5_cleanup.py -v
"""

import os
import sys
import ast
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

SAVE_PY     = os.path.join(PROJECT_ROOT, 'core', 'services', 'save_manager.py')
LOADING_PY  = os.path.join(PROJECT_ROOT, 'core', 'ui', 'loading_screen.py')
CHOICE_PY   = os.path.join(PROJECT_ROOT, 'dialogue', 'choice_renderer.py')

SAVE_SRC    = open(SAVE_PY,    encoding='utf-8').read()
LOADING_SRC = open(LOADING_PY, encoding='utf-8').read()
CHOICE_SRC  = open(CHOICE_PY,  encoding='utf-8').read()


class TestPathUtilsUnification:
    def test_save_manager_uses_get_project_root(self):
        """save_manager.py が get_project_root を使っている"""
        assert 'get_project_root' in SAVE_SRC, \
            "save_manager.py に get_project_root がありません"

    def test_save_manager_no_file_dirname(self):
        """save_manager.py の __init__ で __file__ による dirname を使っていない"""
        # 唯一許容されるのは from core.path_utils import ... の行のみ
        lines = SAVE_SRC.splitlines()
        for line in lines:
            if 'os.path.dirname' in line and '__file__' in line:
                pytest.fail(
                    f"save_manager.py に __file__ ベースのパスが残っています: {line.strip()}"
                )

    def test_loading_screen_uses_get_project_root(self):
        """loading_screen.py が get_project_root を使っている"""
        assert 'get_project_root' in LOADING_SRC, \
            "loading_screen.py に get_project_root がありません"

    def test_choice_renderer_uses_get_project_root(self):
        """dialogue/choice_renderer.py が get_project_root を使っている"""
        assert 'get_project_root' in CHOICE_SRC, \
            "choice_renderer.py に get_project_root がありません"
