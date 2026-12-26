import pygame
import weakref
from core.config import *

# 背景画像スケーリングキャッシュ
_bg_scaled_cache = {}


def get_background_display_size(image_width, image_height, zoom=1.0):
    """Return a stage-sized background rectangle without distorting it.

    ``zoom=1`` means that the whole source image fits inside the virtual
    screen.  Smaller values add black letterbox/pillarbox space; larger
    values enlarge the same aspect-correct rectangle.
    """
    image_width = max(1, int(image_width))
    image_height = max(1, int(image_height))
    fit_scale = min(
        VIRTUAL_WIDTH / image_width,
        VIRTUAL_HEIGHT / image_height,
    )
    return (
        max(1, round(image_width * fit_scale * zoom)),
        max(1, round(image_height * fit_scale * zoom)),
    )

def get_scaled_background(image, new_width, new_height):
    """背景をキャッシュ付きでスケーリング"""
    # キャッシュキーを作成
    # Native images can leave the byte-bounded source cache. An integer id
    # may then be reused by another background; a weak identity avoids both
    # returning its predecessor's pixels and retaining a large native image.
    cache_key = (weakref.ref(image), new_width, new_height)
    
    # キャッシュから取得を試行
    if cache_key in _bg_scaled_cache:
        return _bg_scaled_cache[cache_key]
    
    # スケーリングして新しい画像を作成
    if image.get_size() == (640, 480) and (new_width, new_height) == (1440, 1080):
        # Match the final 640x480 sampling grid, including single dither dots.
        from core.ui.classic import ClassicCanvas
        scaled_image = ClassicCanvas.scale_for_stage(image, (new_width, new_height))
    else:
        scaled_image = pygame.transform.scale(image, (new_width, new_height))
    
    # キャッシュに保存（最大20個まで - 背景は大きいため少なめ）
    if len(_bg_scaled_cache) >= 20:
        # 古いエントリを削除
        oldest_key = next(iter(_bg_scaled_cache))
        del _bg_scaled_cache[oldest_key]
    
    _bg_scaled_cache[cache_key] = scaled_image
    return scaled_image

def show_background(game_state, bg_name, bg_x, bg_y, bg_zoom, fade=0.0):
    """背景を指定位置とズームで表示する"""
    bg_state = game_state['background_state']
    
    # パラメータの範囲制限
    bg_x = max(0.0, min(1.0, bg_x))
    bg_y = max(0.0, min(1.0, bg_y))
    bg_zoom = max(0.1, min(3.0, bg_zoom))

    # 背景名を更新
    bg_state['current_bg'] = bg_name

    # bg_x は背景画像の中心を置く画面内X座標。
    # 0.0=画面左端、0.5=中央、1.0=画面右端として、ズームに依存させない。
    target_center_x, _ = scale_pos(VIRTUAL_WIDTH * bg_x, 0)
    screen_center_x, _ = scale_pos(VIRTUAL_WIDTH / 2, 0)
    offset_x = target_center_x - screen_center_x

    # bg_y は従来どおり、ズーム倍率に応じた移動範囲で扱う。
    if bg_zoom >= 1.0:
        # 拡大時：ズーム倍率に応じて移動可能範囲を制限
        # 仮想解像度基準でオフセットを計算してスケーリング
        virtual_max_offset_y = VIRTUAL_HEIGHT * (bg_zoom - 1.0) / 2
        
        # スケーリングした実際のオフセットを計算
        _, max_offset_y = scale_pos(0, virtual_max_offset_y)
    else:
        # 縮小時：画面中央に余白ができるが、少しの位置調整は可能
        # 仮想解像度基準でオフセットを計算してスケーリング（縮小時）
        virtual_max_offset_y = VIRTUAL_HEIGHT * (1.0 - bg_zoom) / 4
        
        # スケーリングした実際のオフセットを計算
        _, max_offset_y = scale_pos(0, virtual_max_offset_y)

    offset_y = (bg_y - 0.5) * max_offset_y * 2
    
    bg_state['pos'] = [offset_x, offset_y]
    bg_state['zoom'] = bg_zoom
    bg_state['anim'] = None

    try:
        fade_seconds = max(0.0, float(fade))
    except (TypeError, ValueError):
        fade_seconds = 0.0
    fade_duration = int(fade_seconds * 1000)
    bg_state['fade'] = (
        {
            'start_time': pygame.time.get_ticks(),
            'duration': fade_duration,
        }
        if bg_name and fade_duration > 0
        else None
    )

    # storage="" explicitly clears the current background.  Rendering starts
    # from black every frame, so there is no asset to preload in this case.
    if not bg_name:
        return

    # Load and scale the background before returning.  A background command
    # is often followed immediately by a short character crossfade (notably
    # when the editor preview starts at a later step); leaving this work for
    # the first render can consume the entire 150ms character transition.
    image_manager = game_state.get('image_manager')
    if image_manager:
        bg_image = image_manager.get_image('bg', bg_name)
        if bg_image:
            virtual_new_width, virtual_new_height = get_background_display_size(
                bg_image.get_width(), bg_image.get_height(), bg_zoom
            )
            new_width, new_height = scale_size(
                virtual_new_width, virtual_new_height
            )
            if bg_image.get_size() != (new_width, new_height):
                get_scaled_background(bg_image, new_width, new_height)
    
    if DEBUG:
        print(f"背景表示: {bg_name}, オフセット: ({offset_x:.1f}, {offset_y:.1f}), ズーム: {bg_zoom}")

def move_background(game_state, target_x, target_y, duration=600, zoom=1.0):
    """背景を指定位置に移動するアニメーションを設定する"""
    bg_state = game_state['background_state']

    # パラメータの範囲制限
    target_x = max(-0.3, min(0.3, target_x))
    target_y = max(-0.3, min(0.3, target_y))
    zoom = max(0.1, min(3.0, zoom))
    
    # 現在の状態を取得
    current_x, current_y = bg_state['pos']
    current_zoom = bg_state['zoom']
    
    # 目標位置を計算
    if zoom >= 1.0:
        # 拡大時の移動範囲
        # 仮想解像度基準で移動範囲を計算してスケーリング（拡大時）
        virtual_max_move_x = VIRTUAL_WIDTH * (zoom - 1.0) / 2
        virtual_max_move_y = VIRTUAL_HEIGHT * (zoom - 1.0) / 2
        
        # スケーリングした実際の移動範囲を計算
        max_move_x, max_move_y = scale_pos(virtual_max_move_x, virtual_max_move_y)
    else:
        # 縮小時の移動範囲（制限的）
        # 仮想解像度基準で移動範囲を計算してスケーリング（縮小時）
        virtual_max_move_x = VIRTUAL_WIDTH * (1.0 - zoom) / 4
        virtual_max_move_y = VIRTUAL_HEIGHT * (1.0 - zoom) / 4
        
        # スケーリングした実際の移動範囲を計算
        max_move_x, max_move_y = scale_pos(virtual_max_move_x, virtual_max_move_y)
    
    offset_x = target_x * max_move_x * 2
    offset_y = target_y * max_move_y * 2
    
    final_target_x = current_x + offset_x
    final_target_y = current_y + offset_y
    
    # 最終位置の範囲制限
    if zoom >= 1.0:
        max_final_x = SCREEN_WIDTH * (zoom - 1.0) / 2
        max_final_y = SCREEN_HEIGHT * (zoom - 1.0) / 2
    else:
        max_final_x = SCREEN_WIDTH * (1.0 - zoom) / 4
        max_final_y = SCREEN_HEIGHT * (1.0 - zoom) / 4

    final_target_x = max(-max_final_x, min(max_final_x, final_target_x))
    final_target_y = max(-max_final_y, min(max_final_y, final_target_y))
    
    # アニメーション情報を設定
    start_time = pygame.time.get_ticks()
    bg_state['anim'] = {
        'start_x': current_x,
        'start_y': current_y,
        'target_x': final_target_x,
        'target_y': final_target_y,
        'start_zoom': current_zoom,
        'target_zoom': zoom,
        'start_time': start_time,
        'duration': duration
    }
    
    if DEBUG:
        print(f"背景移動アニメーション開始: 相対移動({target_x}, {target_y}) -> 最終位置({final_target_x}, {final_target_y}), zoom: {current_zoom} -> {zoom}, 時間: {duration}ms")

def update_background_animation(game_state):
    """背景アニメーションを更新する"""
    bg_state = game_state['background_state']
    
    fade = bg_state.get('fade')
    if fade and pygame.time.get_ticks() - fade['start_time'] >= fade['duration']:
        bg_state['fade'] = None

    if not bg_state['anim']:
        return
    
    current_time = pygame.time.get_ticks()
    anim_data = bg_state['anim']
    
    # 経過時間の計算
    elapsed = current_time - anim_data['start_time']
    
    if elapsed >= anim_data['duration']:
        # アニメーション完了
        bg_state['pos'] = [anim_data['target_x'], anim_data['target_y']]
        bg_state['zoom'] = anim_data['target_zoom']
        bg_state['anim'] = None
    else:
        # アニメーション進行中
        progress = elapsed / anim_data['duration']  # 0.0～1.0
        
        # 現在位置を線形補間で計算
        current_x = anim_data['start_x'] + (anim_data['target_x'] - anim_data['start_x']) * progress
        current_y = anim_data['start_y'] + (anim_data['target_y'] - anim_data['start_y']) * progress
        current_zoom = anim_data['start_zoom'] + (anim_data['target_zoom'] - anim_data['start_zoom']) * progress
        
        # 位置を更新
        bg_state['pos'] = [current_x, current_y]
        bg_state['zoom'] = current_zoom

def draw_background(game_state):
    """背景を描画する（遅延ロード対応）"""
    screen = game_state['screen']
    bg_state = game_state['background_state']
    image_manager = game_state['image_manager']

    # 全画面を黒で塗りつぶし（ピラーボックス用）
    screen.fill((0, 0, 0))

    # 現在の背景を取得
    bg_name = bg_state['current_bg']

    # 初期状態では背景キーがまだない。NoneをImageManagerへ渡すと、
    # 毎フレーム「bg/None」という誤解を招く検索ログと無駄な分岐が発生する。
    if not bg_name:
        return

    # 頻繁に呼ばれるのでログ出力しない

    # 遅延ロードで背景画像を取得
    bg_image = image_manager.get_image("bg", bg_name)

    if bg_image:
        pass  # 背景画像取得成功（ログ出力しない）
    else:
        if DEBUG:
            print(f"[BG] 背景画像が見つかりません: {bg_name}, デフォルトにフォールバック")
        
        # 背景がない場合は黒で塗りつぶし
        screen.fill((0, 0, 0))
        if DEBUG:
            print(f"[BG] 背景画像が見つかりません。黒で塗りつぶし: {bg_name}")
        return
    
    try:
        zoom = bg_state['zoom']

        # zoom=1.0 で元画像全体が画面内に収まる大きさにする。
        # 画面サイズへ直接引き伸ばすと、縦長素材が横長に潰れてしまう。
        virtual_new_width, virtual_new_height = get_background_display_size(
            bg_image.get_width(), bg_image.get_height(), zoom
        )
        new_width, new_height = scale_size(
            virtual_new_width, virtual_new_height
        )
        
        # 背景画像をスケール（キャッシュ使用）
        if bg_image.get_size() != (new_width, new_height):
            scaled_bg = get_scaled_background(bg_image, new_width, new_height)
        else:
            scaled_bg = bg_image
        
        # 描画位置を計算
        # 背景の中心が画面の中心に来るように、オフセットを適用
        # 仮想解像度基準で中央位置を計算してスケーリング
        virtual_center_x = VIRTUAL_WIDTH // 2
        virtual_center_y = VIRTUAL_HEIGHT // 2
        
        # スケーリングした実際の中央位置を計算
        center_x, center_y = scale_pos(virtual_center_x, virtual_center_y)
        
        pos_x = int(center_x - new_width // 2 + bg_state['pos'][0])
        pos_y = int(center_y - new_height // 2 + bg_state['pos'][1])
        
        # 背景を描画。fade 中だけ一時 Surface に alpha を設定し、
        # 共有スケールキャッシュ自体は変更しない。
        fade = bg_state.get('fade')
        if fade:
            duration = max(1, fade.get('duration', 0))
            elapsed = max(0, pygame.time.get_ticks() - fade.get('start_time', 0))
            alpha = max(0, min(255, round(255 * elapsed / duration)))
            if alpha < 255:
                faded_bg = scaled_bg.copy()
                faded_bg.set_alpha(alpha)
                screen.blit(faded_bg, (pos_x, pos_y))
            else:
                bg_state['fade'] = None
                screen.blit(scaled_bg, (pos_x, pos_y))
        else:
            screen.blit(scaled_bg, (pos_x, pos_y))
            
    except Exception as e:
        if DEBUG:
            print(f"背景描画エラー: {e}")
        # エラー時は紫で塗りつぶし
        screen.fill((100, 0, 100))
