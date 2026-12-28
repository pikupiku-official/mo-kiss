"""Scene-owned character images, cached at their actual drawing sizes.

Keeping native 4K canvases as scale-cache keys pins tens of MB for each tiny
expression part. Cache by asset name instead, and retain only the resized
pixels and source dimensions. Preparation runs while the loading screen is up.
"""

from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor, wait
from threading import current_thread, main_thread
from typing import NamedTuple
from dataclasses import dataclass
import math

import pygame
import numpy as np

try:
    import cv2
except (ImportError, OSError):
    cv2 = None

from core.config import SCALE, VIRTUAL_HEIGHT, VIRTUAL_WIDTH
from core.ui.classic import CLASSIC_SIZE
from core.ui.loading_screen import refresh_loading_window, report_loading_progress


PARTS = ('brow', 'eye', 'mouth', 'cheek', 'effect', 'accessory')
RENDER_CACHE_BYTES = 256 * 1024 * 1024


class ImageGeometry(NamedTuple):
    width: int
    height: int

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height


@dataclass
class CharacterImage:
    pixels: pygame.Surface
    bounds: pygame.Rect
    size: tuple

    def get_width(self):
        return self.size[0]

    def get_height(self):
        return self.size[1]

    def get_size(self):
        return self.size

    def get_bounding_rect(self, min_alpha=1):
        return self.bounds.copy()


def image_pixels(image, position):
    """Resolve compact pixels to their original canvas placement."""
    if isinstance(image, CharacterImage):
        return image.pixels, (int(position[0]) + image.bounds.x,
                              int(position[1]) + image.bounds.y)
    return image, position


def character_scale(geometry, zoom):
    return float(zoom) * (VIRTUAL_HEIGHT / geometry.get_height()) * SCALE


def _filter_character(pixels, *, area_sampling=False):
    """Suppress sampling shimmer once per cached pose, before presentation."""
    if pixels.get_bytesize() != 4 or pixels.get_masks()[3] != 0xff000000:
        return pixels
    # Premultiply so transparent RGB does not bleed into hair and facial lines.
    raw = np.frombuffer(pixels.get_view("0"), np.uint8).reshape(
        pixels.get_height(), pixels.get_width(), 4)
    if cv2 is not None:
        premul = cv2.cvtColor(raw, cv2.COLOR_RGBA2mRGBA)
        # Composite already softens horizontal detail. Keep more of it when
        # area sampling, but smooth thin horizontal strokes moving vertically.
        sx, sy = (0.48, 0.70) if area_sampling else (0, 0)
        cv2.GaussianBlur(premul, (3, 3), sx, sigmaY=sy, dst=premul,
                         borderType=cv2.BORDER_REPLICATE)
        cv2.cvtColor(premul, cv2.COLOR_mRGBA2RGBA, dst=raw)
    else:
        values = raw.astype(np.uint16)
        values[:, :, :3] = (values[:, :, :3] * values[:, :, 3:] + 127) // 255
        for axis in (0, 1):
            v = values.swapaxes(0, axis)
            pad = np.pad(v, ((1, 1), (0, 0), (0, 0)), mode="edge")
            v[:] = (pad[:-2] + 2 * v + pad[2:] + 2) // 4
        alpha = np.maximum(values[:, :, 3:], 1)
        raw[:, :, :3] = (values[:, :, :3] * 255 + alpha // 2) // alpha
        raw[:, :, 3:] = values[:, :, 3:]
    return pixels


class CharacterLayer:
    """Resolve the complete pose at 480p before movies, UI and composite."""

    def __init__(self):
        self.stage = pygame.Surface((VIRTUAL_WIDTH, VIRTUAL_HEIGHT), pygame.SRCALPHA, 32)
        self.previous = None
        self.revision = 0
        self.detail = None
        self.pose_960 = None
        self.output = pygame.Surface(self.stage.get_size(), pygame.SRCALPHA, 32)
        # Inverse of the presenter's point sampling. At 9:4, nearest sampling
        # at (4*x-1)/9 picks the same far edge as ClassicCanvas.scale_for_stage.
        self.to_classic = np.array([[4, 0, -1], [0, 4, -1]], np.float32) / 9

    @staticmethod
    def resolve(raw):
        # Average covered colour, including partially transparent hair and fades.
        premul = cv2.cvtColor(raw, cv2.COLOR_RGBA2mRGBA)
        small = cv2.resize(premul, CLASSIC_SIZE, interpolation=cv2.INTER_AREA)
        y = cv2.cvtColor(small, cv2.COLOR_BGRA2GRAY).astype(np.float32)
        low = cv2.GaussianBlur(y, (7, 5), 1.2, sigmaY=0.8)
        # Keep the silhouette soft. Limit bright overshoot more than dark ink.
        alpha = cv2.extractChannel(small, 3)
        interior = cv2.erode(alpha, np.ones((3, 5), np.uint8))
        detail = np.clip((y - low) * 0.85, -49, 28)
        gain = np.rint(detail * (interior / np.float32(255))).astype(np.int16)
        channels = cv2.split(small)
        for color in channels[:3]:
            cv2.add(color, gain, dst=color, dtype=cv2.CV_8U)
            cv2.min(color, alpha, dst=color)
        return cv2.merge(channels)

    def present(self, screen, *, high_resolution=False):
        pixels = np.frombuffer(self.stage.get_view('0'), np.uint8).reshape(
            VIRTUAL_HEIGHT, VIRTUAL_WIDTH, 4)
        # Text reveal and static poses reuse the previous result, never a
        # previous background. Compare pixels so blink/haze/fade changes count.
        if (self.previous is None or high_resolution != (self.pose_960 is not None)
                or cv2.norm(pixels, self.previous, cv2.NORM_INF)):
            if high_resolution:
                # Reuse the area average for the 480p image under the UI.
                # The 960p lines need no extra sharpening before RCA.
                premul = cv2.cvtColor(pixels, cv2.COLOR_RGBA2mRGBA)
                self.pose_960 = cv2.resize(premul, (1280, 960), interpolation=cv2.INTER_AREA)
                frame = cv2.resize(self.pose_960, CLASSIC_SIZE, interpolation=cv2.INTER_AREA)
            else:
                self.pose_960 = None
                self.detail = None
                frame = self.resolve(pixels)
            self.revision += 1
            dest = np.frombuffer(self.output.get_view('0'), np.uint8).reshape(pixels.shape)
            cv2.warpAffine(frame, self.to_classic, screen.get_size(), dst=dest,
                           flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
            del dest
            if self.previous is None:
                self.previous = pixels.copy()
            else:
                np.copyto(self.previous, pixels)
        screen.blit(self.output, (0, 0), special_flags=pygame.BLEND_PREMULTIPLIED)


class CharacterImages:
    def __init__(self, image_manager, budget=RENDER_CACHE_BYTES, *, area_sampling=False):
        self.image_manager = image_manager
        self.area_sampling = area_sampling
        self.layer = None
        self.budget = budget
        self.images = OrderedDict()
        self.dimensions = {}
        self.bytes = 0

    def geometry(self, category, key):
        if not key:
            return None
        identity = (category, key)
        if identity not in self.dimensions:
            dimensions = getattr(self.image_manager, 'get_image_dimensions', None)
            size = dimensions(category, key) if dimensions else None
            if size is not None:
                self.dimensions[identity] = ImageGeometry(*size)
                return self.dimensions[identity]
            image = self.image_manager.get_image(category, key)
            if image is None:
                self.dimensions[identity] = None
                return None
            self.dimensions[identity] = ImageGeometry(image.get_width(), image.get_height())
        return self.dimensions[identity]

    def get(self, category, key, scale, *, resample=False):
        if not key:
            return None
        geometry = self.geometry(category, key)
        if geometry is None:
            return None
        size = (max(1, int(geometry.width * scale)), max(1, int(geometry.height * scale)))
        identity = (category, key, size)
        image = self.images.get(identity)
        if image is not None:
            self.images.move_to_end(identity)
            return image
        # Continuous zoom sizes can reuse a larger prepared rendition. The
        # transparent canvas is represented by geometry, so only visible
        # pixels need scaling and native 4K assets never churn every frame.
        candidates = [candidate for (kind, name, candidate_size), candidate in self.images.items()
                      if resample and (kind, name) == (category, key)
                      and candidate_size[0] >= size[0] and candidate_size[1] >= size[1]]
        if candidates:
            candidate = max(candidates, key=lambda item: item.get_width() * item.get_height())
            candidate_size = candidate.size
            x_ratio = size[0] / candidate_size[0]
            y_ratio = size[1] / candidate_size[1]
            left = math.floor(candidate.bounds.left * x_ratio)
            top = math.floor(candidate.bounds.top * y_ratio)
            right = math.ceil(candidate.bounds.right * x_ratio)
            bottom = math.ceil(candidate.bounds.bottom * y_ratio)
            bounds = pygame.Rect(left, top, max(1, right - left), max(1, bottom - top))
            pixels = pygame.transform.smoothscale(candidate.pixels, bounds.size)
            image = CharacterImage(pixels, bounds, size)
            # Intermediate zoom frames are transient. Do not fill the LRU
            # with them or repeatedly resample the previous frame.
            return image
        source = self.image_manager.get_image(category, key)
        if source is None:
            return None
        image = self._resize(source, size, area_sampling=self.area_sampling and category != 'cg')
        self._store(identity, image)
        return image

    @staticmethod
    def _resize(source, size, *, area_sampling=False):
        scaled = source if size == source.get_size() else pygame.transform.smoothscale(source, size)
        bounds = scaled.get_bounding_rect(min_alpha=1)
        # One transparent border pixel preserves filtered edges when this
        # rendition is used as the source for an intermediate zoom size.
        bounds = bounds.inflate(2, 2).clip(scaled.get_rect()) if bounds else pygame.Rect(0, 0, 1, 1)
        pixels = scaled.subsurface(bounds).copy()
        return CharacterImage(_filter_character(pixels, area_sampling=area_sampling), bounds, size)

    def _store(self, identity, image):
        cost = image.pixels.get_pitch() * image.pixels.get_height()
        # An unusually large authored zoom can still draw, without evicting
        # the whole scene or permanently retaining an oversized canvas.
        if cost <= self.budget:
            while self.images and self.bytes + cost > self.budget:
                _, oldest = self.images.popitem(last=False)
                self.bytes -= oldest.pixels.get_pitch() * oldest.pixels.get_height()
            self.images[identity] = image
            self.bytes += cost

    def prepare(self, category, key, scales):
        for identity, image in self._prepare(category, key, scales):
            self._store(identity, image)

    def _prepare(self, category, key, scales):
        geometry = self.geometry(category, key)
        if geometry is None:
            return []
        sizes = {(max(1, int(geometry.width * scale)), max(1, int(geometry.height * scale)))
                 for scale in scales}
        missing = [size for size in sizes if (category, key, size) not in self.images]
        if not missing:
            return []
        source = self.image_manager.get_image(category, key)
        if source is None:
            return []
        area = self.area_sampling and category != 'cg'
        return [((category, key, size), self._resize(source, size, area_sampling=area))
                for size in sorted(missing)]

    def prepare_many(self, requests):
        """Decode independent assets two at a time; retain the authored LRU order.

        Only two jobs may be in flight, so large native canvases and completed
        renditions cannot accumulate behind a slow asset. Cache writes and
        progress reporting stay on the caller's thread.
        """
        pending = deque()
        jobs = iter(requests.items())

        def submit_next(executor):
            item = next(jobs, None)
            if item is not None:
                (category, key), scales = item
                # Read metadata on the caller, before a worker uses geometry.
                self.geometry(category, key)
                pending.append(executor.submit(self._prepare, category, key, scales))

        with ThreadPoolExecutor(max_workers=2) as executor:
            submit_next(executor)
            submit_next(executor)
            while pending:
                future = pending.popleft()
                # Main-thread window controls remain live during slow decodes.
                if current_thread() is main_thread() and pygame.display.get_init():
                    while not wait((future,), timeout=0.016).done:
                        if not refresh_loading_window():
                            pygame.event.pump()
                for identity, image in future.result():
                    self._store(identity, image)
                del future
                yield
                submit_next(executor)


def character_images(game_state):
    cache = game_state.get('_character_images')
    manager = game_state['image_manager']
    if cache is None or cache.image_manager is not manager:
        screen = game_state.get('screen')
        use_area = (cv2 is not None and screen is not None
                    and screen.get_size() == (VIRTUAL_WIDTH, VIRTUAL_HEIGHT))
        cache = CharacterImages(manager, area_sampling=use_area)
        game_state['_character_images'] = cache
    return cache


def prepare_character_images(game_state, *, cancelled=None, progress=report_loading_progress):
    """Prepare the poses used by this scene before starting its animation clock.

    Walk IR in authoring order to inherit torso, size and unchanged parts.
    This is read-only: branches, flags and the live character state are untouched.
    Small expressions are prepared before playback instead of decoded/scaled
    on the first frame of every SKIP transition.
    """
    cache = character_images(game_state)
    poses = {}
    requests = {}
    steps = (game_state.get('ir_data') or {}).get('steps', [])
    for step_index, step in enumerate(steps):
        for action in step.get('actions') or []:
            kind = action.get('action')
            if kind not in ('chara_show', 'chara_shift'):
                continue
            params = action.get('params') or {}
            target = action.get('target') or params.get('name')
            if not target:
                continue
            pose = poses.setdefault(target, {'torso': target, 'size': 1.0})
            if kind == 'chara_show':
                pose = {'torso': params.get('torso') or target, 'size': 1.0}
                poses[target] = pose
            pose.update({key: value for key, value in params.items()
                         if key in ('torso', 'size') + PARTS})
            torso = cache.geometry('torso', pose.get('torso'))
            if torso is None or torso.height <= 0:
                continue
            try:
                zoom = float(pose.get('size', 1.0))
            except (TypeError, ValueError):
                zoom = 1.0
            scale = character_scale(torso, zoom)
            requests.setdefault(('torso', pose['torso']), set()).add(scale)
            for part in PARTS:
                key = pose.get(part)
                if key:
                    requests.setdefault((part, key), set()).add(scale)
                    if part == 'eye' and str(key).rsplit('_', 1)[-1] in ('00', '01'):
                        base = str(key).rsplit('_', 1)[0]
                        available = getattr(cache.image_manager, 'image_paths', {}).get('eye', {})
                        for suffix in ('01', '02'):
                            blink = f'{base}_{suffix}'
                            if blink in available:
                                requests.setdefault(('eye', blink), set()).add(scale)
        progress(10 + 15 * (step_index + 1) / len(steps))
    # Keep the beginning of very large scenes warm if they exceed the budget.
    progress(25)
    ordered = {identity: requests[identity] for identity in reversed(requests)}
    for index, _ in enumerate(cache.prepare_many(ordered)):
        if cancelled is not None and cancelled.is_set():
            return
        progress(25 + 70 * (index + 1) / len(requests))
    from .cg_manager import prepare_cg_images
    prepare_cg_images(game_state)
    progress(95)
