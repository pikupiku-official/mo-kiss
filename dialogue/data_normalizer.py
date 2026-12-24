from core.config import *

def normalize_dialogue_data(raw_data):
    """dialogue_loader.pyの辞書リストを正規化して統一された構造にする"""
    # デバッグ出力削除
    
    if not raw_data:
        return get_default_normalized_dialogue()
    
    class CustomList(list):
        def append(self, item):
            if isinstance(item, list):
                while len(item) < 12:
                    item.append(None)
                if len(item) == 12:
                    item.append(False)
                item.append({"effect": current_effect, "accessory": current_accessory})
            super().append(item)

    normalized_data = CustomList()
    character_torso = {}
    character_face_parts = {}
    current_bg = None  # 初期背景はなし
    current_char = None
    current_eye = ""
    current_mouth = ""
    current_brow = ""
    current_cheek = ""
    current_effect = ""
    current_accessory = ""
    current_blink = True  # デフォルトでまばたき有効
    current_bgm = None
    current_bgm_volume = 0.1
    current_bgm_loop = True
    
    # An overlay setup is commonly authored as movie first, then background.
    # The background must be published before the first movie frame is drawn;
    # otherwise IR mode spends the movie fade on the initial black canvas.
    # Normalize that adjacent setup pair into background -> movie order while
    # preserving all other source ordering.
    ordered_raw_data = []
    raw_index = 0
    raw_entries = list(raw_data)
    while raw_index < len(raw_entries):
        entry = raw_entries[raw_index]
        next_entry = (
            raw_entries[raw_index + 1]
            if raw_index + 1 < len(raw_entries)
            else None
        )
        if (
            isinstance(entry, dict)
            and entry.get('type') == 'movie_show'
            and isinstance(next_entry, dict)
            and next_entry.get('type') in ('background', 'bg_show')
        ):
            ordered_raw_data.extend((next_entry, entry))
            raw_index += 2
            continue
        ordered_raw_data.append(entry)
        raw_index += 1

    for i, entry in enumerate(ordered_raw_data):
        if not entry or not isinstance(entry, dict):
            continue
        
        entry_type = entry.get('type')
        
        if entry_type == 'background':
            current_bg = entry['value']
            # Legacy [bg] tags used to update only the dialogue metadata. In
            # IR mode that meant the background never reached the renderer.
            # Emit the same explicit action as [bg_show] so both runtime paths
            # publish the background immediately.
            bg_show_command = f"_BG_SHOW_{current_bg}_0.5_0.5_1.0"
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth,
                current_brow, current_cheek, bg_show_command, current_bgm,
                current_bgm_volume, current_bgm_loop, current_char, False
            ])
            if DEBUG:
                print(f"背景設定: {current_bg}")

        elif entry_type == 'bg_show':
            # 背景表示コマンドを追加
            bg_show_command = f"_BG_SHOW_{entry['storage']}_{entry['x']}_{entry['y']}_{entry['zoom']}"
            normalized_data.append([
                entry['storage'], current_char, current_eye, current_mouth, current_brow, current_cheek,
                bg_show_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False,
                False, {"fade": entry.get("fade", 0.0)},
            ])
            current_bg = entry['storage']
            # デバッグ出力削除
                
        elif entry_type in (
            'movie_show', 'movie_hide',
            'rain_sound', 'rain_sound_stop',
            'haze_show', 'haze_hide',
        ):
            # Preserve continuous overlay/ambience commands for the IR builder.
            normalized_data.append(dict(entry))

        elif entry_type == 'bg_move':
            # 背景移動コマンドを追加
            bg_move_command = f"_BG_MOVE_{entry['left']}_{entry['top']}_{entry['time']}_{entry['zoom']}"
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                bg_move_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False
            ])
            # デバッグ出力削除
                
        elif entry_type in ('cg_show', 'cg_shift', 'cg_hide'):
            # Keep the legacy list representation compatible with the normal
            # path while carrying CG attributes losslessly in metadata.
            cg_params = {
                key: entry[key]
                for key in ('storage', 'left', 'top', 'zoom', 'time', 'fade')
                if key in entry and entry.get(key) is not None
            }
            cg_command = {
                'cg_show': '_CG_SHOW',
                'cg_shift': '_CG_SHIFT',
                'cg_hide': '_CG_HIDE',
            }[entry_type]
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth,
                current_brow, current_cheek, cg_command, current_bgm,
                current_bgm_volume, current_bgm_loop, current_char, False,
                False, cg_params,
            ])

        elif entry_type == 'chara_shift':
            char_name = entry['name']
            if entry.get('torso'):
                character_torso[char_name] = entry['torso']
            torso_id = entry.get('torso', character_torso.get(char_name, char_name))
            character_torso[char_name] = torso_id
            current_char = torso_id
            face_parts = character_face_parts.setdefault(char_name, {
                'eye': '',
                'mouth': '',
                'brow': '',
                'cheek': '',
                'effect': '',
                'accessory': '',
            })
            for part in ('eye', 'mouth', 'brow', 'cheek', 'effect', 'accessory'):
                if part in entry and entry[part] is not None:
                    face_parts[part] = entry[part]
            current_eye = face_parts['eye']
            current_mouth = face_parts['mouth']
            current_brow = face_parts['brow']
            current_cheek = face_parts['cheek']
            current_effect = face_parts['effect']
            current_accessory = face_parts['accessory']
            show_x = entry.get('x')
            show_y = entry.get('y')
            size = entry.get('size')
            fade = entry.get('fade', 0)
            shift_params = {
                key: entry[key]
                for key in (
                    'x',
                    'y',
                    'size',
                    'fade',
                    'move',
                    'time',
                    'effect',
                    'accessory',
                )
                if key in entry and entry[key] is not None
            }
            command_text = f"_CHARA_SHIFT_{char_name}"
            normalized_data.append([
                current_bg, torso_id, current_eye, current_mouth, current_brow, current_cheek,
                command_text, current_bgm, current_bgm_volume, current_bgm_loop, char_name, False,
                False, shift_params
            ])

        elif entry_type == 'character':
            # キャラクター論理名を取得
            char_name = entry['name']
            torso_id = entry.get('torso', char_name)
            character_torso[char_name] = torso_id
            current_char = torso_id
            current_effect = entry.get('effect', '')
            current_accessory = entry.get('accessory', '')
            current_eye = entry['eye']
            current_mouth = entry['mouth']
            current_brow = entry['brow']
            current_cheek = entry.get('cheek', '')
            character_face_parts[char_name] = {
                'eye': current_eye,
                'mouth': current_mouth,
                'brow': current_brow,
                'cheek': current_cheek,
                'effect': current_effect,
                'accessory': current_accessory,
            }
            current_blink = entry.get('blink', True)
            show_x = entry.get('show_x', 0.5)
            show_y = entry.get('show_y', 0.5)
            size = entry.get('size', 1.0)
            fade = entry.get('fade')
            if fade is None:
                fade = CHARA_TRANSITION_DEFAULT_MS / 1000.0
            command_text = f"_CHARA_NEW_{torso_id}_{show_x}_{show_y}_{size}_{current_blink}_{fade}_{char_name}"
            normalized_data.append([
                current_bg, torso_id, current_eye, current_mouth, current_brow, current_cheek,
                command_text, current_bgm, current_bgm_volume, current_bgm_loop, char_name, False
            ])
            # デバッグ出力削除
                
        elif entry_type == 'bgm':
            current_bgm = entry['file']
            current_bgm_volume = entry['volume']
            current_bgm_loop = entry['loop']
            bgm_play_command = f"_BGM_PLAY_{current_bgm}_{current_bgm_volume}_{current_bgm_loop}"
            bgm_params = {
                'file': current_bgm,
                'volume': current_bgm_volume,
                'loop': current_bgm_loop,
                'fade_time': entry.get('fade_time', 0.0),
                'start': entry.get('start', 0.0),
                'end': entry.get('end'),
            }
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                bgm_play_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False,
                False, bgm_params
            ])
            
        elif entry_type == 'bgm_pause':
            # BGM一時停止コマンドを辞書形式で保持してフェードタイム情報を含める
            bgm_pause_data = {
                'type': 'bgm_pause',
                'fade_time': entry.get('fade_time', 0.0)
            }
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                "_BGM_PAUSE", current_bgm, current_bgm_volume, current_bgm_loop, current_char, False, bgm_pause_data
            ])
            current_bgm = None
            if DEBUG:
                print(f"BGM一時停止コマンド追加: fade_time={entry.get('fade_time', 0.0)}")
                
        elif entry_type == 'bgm_unpause':
            # BGM再生開始コマンドを辞書形式で保持してフェードタイム情報を含める
            bgm_unpause_data = {
                'type': 'bgm_unpause',
                'fade_time': entry.get('fade_time', 0.0)
            }
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                "_BGM_UNPAUSE", current_bgm, current_bgm_volume, current_bgm_loop, current_char, False, bgm_unpause_data
            ])
            if DEBUG:
                print(f"BGM再生開始コマンド追加: fade_time={entry.get('fade_time', 0.0)}")

        elif entry_type == 'bgm_end':
            bgm_end_data = {
                'type': 'bgm_end',
                'fade_time': entry.get('fade_time', 1.0),
            }
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                "_BGM_END", current_bgm, current_bgm_volume, current_bgm_loop, current_char, False,
                bgm_end_data
            ])
            current_bgm = None
                
        elif entry_type == 'se':
            # SE再生コマンドを正規化形式で追加
            se_block_flag = "true" if entry.get('block', False) else "false"
            se_command = f"_SE_PLAY_{entry['file']}_{entry['volume']}_{entry['frequency']}_{se_block_flag}"
            se_params = {
                'file': entry['file'],
                'volume': entry['volume'],
                'frequency': entry['frequency'],
                'block': entry.get('block', False),
                'start': entry.get('start', 0.0),
                'end': entry.get('end'),
            }
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                se_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False,
                False, se_params
            ])
            if DEBUG:
                print(f"SE再生コマンド追加: {entry['file']} (volume={entry['volume']}, frequency={entry['frequency']})")

        elif entry_type == 'se_stop':
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                "_SE_STOP", current_bgm, current_bgm_volume, current_bgm_loop, current_char, False
            ])
                
        elif entry_type == 'dialogue':
            # セリフデータを正規化形式で追加（スクロール情報も含む）
            scroll_continue = entry.get('scroll_continue', False)
            dialogue_char = entry['character']
            converted_char = entry.get('torso') or character_torso.get(dialogue_char, dialogue_char)
            
            # 対話時の顔パーツもファイル名をそのまま使用
            dialogue_eye = entry['eye']
            dialogue_mouth = entry['mouth']
            dialogue_brow = entry['brow']
            dialogue_cheek = entry.get('cheek', '')
            current_effect = entry.get('effect', '')
            current_accessory = entry.get('accessory', '')
            
            
            normalized_data.append([
                entry['background'], converted_char, dialogue_eye, dialogue_mouth, dialogue_brow, dialogue_cheek,
                entry['text'], entry['bgm'], entry['bgm_volume'], entry['bgm_loop'], dialogue_char,  # 話者表示は元の名前を使用
                scroll_continue,  # スクロール継続フラグ
                bool(entry.get('force_female', False))  # 行単位の女性色指定
            ])
            if 'monologue' in entry:
                normalized_data[-1][13]['monologue'] = entry['monologue']
                
        elif entry_type == 'move':
            # 移動コマンドを正規化形式で追加
            zoom_value = entry.get('zoom', '1.0')
            move_command = f"_MOVE_{entry['left']}_{entry['top']}_{entry['time']}_{zoom_value}"
            # 論理名をそのまま使用（active_charactersと一致させる）
            move_char = entry['character']
            normalized_data.append([
                current_bg, move_char, current_eye, current_mouth, current_brow, current_cheek,
                move_command, current_bgm, current_bgm_volume, current_bgm_loop, move_char, False
            ])
            if DEBUG:
                print(f"移動コマンド追加: {entry['character']} -> ({entry['left']}, {entry['top']}) zoom: {zoom_value}")

        elif entry_type == 'hide':
            # キャラクター退場コマンドを正規化形式で追加
            # 論理名をそのまま使用（active_charactersと一致させる）
            hide_char = entry['character']
            fade = entry.get('fade')
            if fade is None:
                fade = CHARA_TRANSITION_DEFAULT_MS / 1000.0
            hide_command = f"_CHARA_HIDE_{hide_char}_{fade}"
            normalized_data.append([
                current_bg, hide_char, current_eye, current_mouth, current_brow, current_cheek,
                hide_command, current_bgm, current_bgm_volume, current_bgm_loop, hide_char, False
            ])
            if DEBUG:
                print(f"退場コマンド追加: {entry['character']} (fade={fade})")

        elif entry_type == 'scroll_stop':
            # スクロール停止コマンドを正規化形式で追加
            scroll_stop_command = "_SCROLL_STOP"
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                scroll_stop_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False
            ])
            if DEBUG:
                print(f"スクロール停止コマンド追加: {scroll_stop_command}")

        elif entry_type == 'choice':
            # 選択肢コマンドを正規化形式で追加
            options = entry.get('options', [])
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                "_CHOICE_", current_bgm, current_bgm_volume, current_bgm_loop, current_char, False, options
            ])
            if DEBUG:
                print(f"選択肢コマンド追加: {options}")
                
        elif entry_type == 'fadeout':
            # フェードアウトコマンドを追加
            fade_color = entry.get('color', 'black')
            fade_time = entry.get('time', 1.0)
            fadeout_command = f"_FADEOUT_{fade_color}_{fade_time}"
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                fadeout_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False,
                {'color': fade_color, 'time': fade_time}
            ])
        
        elif entry_type == 'if_start':
            # if条件分岐開始 - 辞書形式をそのまま保持
            normalized_data.append(entry)
            if DEBUG:
                print(f"if_start追加: {entry}")
        
        elif entry_type == 'if_end':
            # if条件分岐終了 - 辞書形式をそのまま保持
            normalized_data.append(entry)
            if DEBUG:
                print(f"if_end追加: {entry}")
        
        elif entry_type == 'flag_set':
            # フラグ設定 - 辞書形式をそのまま保持
            normalized_data.append(entry)
            if DEBUG:
                print(f"flag_set追加: {entry}")
        
        elif entry_type == 'event_unlock':
            # イベント解禁 - 辞書形式をそのまま保持
            normalized_data.append(entry)
            print(f"[NORMALIZE] event_unlock追加: {entry}")

        elif entry_type == 'event_control':
            normalized_data.append(entry)

        elif entry_type == 'standalone_step':
            normalized_data.append(entry)
                
        
        elif entry_type == 'chara_shift':
            current_effect = entry.get('effect', '')
            if 'accessory' in entry:
                current_accessory = entry['accessory']
            # preserve chara_shift as dict entry
            normalized_data.append(entry)

        elif entry_type == 'fadein':
            # フェードインコマンドを追加
            fadein_command = f"_FADEIN_{entry['time']}"
            normalized_data.append([
                current_bg, current_char, current_eye, current_mouth, current_brow, current_cheek,
                fadein_command, current_bgm, current_bgm_volume, current_bgm_loop, current_char, False
            ])
            if DEBUG:
                print(f"フェードイン正規化: {fadein_command}")
    
    # 対話テキストエントリが含まれているかチェック
    dialogue_count = 0
    for i, entry in enumerate(normalized_data):
        if isinstance(entry, dict):
            continue
        if len(entry) > 6 and entry[6] and not entry[6].startswith('_'):
            dialogue_count += 1
    
    if not normalized_data:
        return get_default_normalized_dialogue()
    
    return normalized_data

def get_default_normalized_dialogue():
    """デフォルトの正規化された対話データを返す"""
    print("警告: get_default_normalized_dialogue()が呼ばれました")
    import traceback
    traceback.print_stack()  # 呼び出し元を特定
    
    return [
        [None, "桃子", "", "", "", "", 
         "デフォルトのテキストです。", None, 0.1, True, "桃子", False],
        [None, "桃子", "", "", "", "", 
         "デフォルトのテキストです。", None, 0.1, True, "桃子", False]
    ]
