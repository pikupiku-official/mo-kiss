"""Two sampling rates for dialogue, sharing one RCA response."""
import cv2
import numpy as np
import pygame

SIZE = (1280, 960)
# Chroma has the widest horizontal support (four samples either side).
_SUPPORT = np.ones((1, 9), np.uint8)


def _pixels(surface):
    return np.frombuffer(surface.get_view("0"), np.uint8).reshape(
        surface.get_height(), surface.get_width(), 4)


class PortraitDetail:
    """Owned by one character layer. Cache only the scene below the HUD."""

    def __init__(self):
        self.key = None
        self.picture = pygame.Surface(SIZE, 0, 32)
        self.output = pygame.Surface(SIZE, 0, 32)
        self.scaled = None
        self.faded = None
        self.ycc = np.empty((960, 1280, 3), np.uint8)
        self.temp = np.empty((960, 1280), np.uint8)

    def _filter(self, before_ui, composite):
        # Keep one colour signal across the silhouette. Only the brightness
        # of fine lines needs the extra samples. Mix in a little of the
        # classic luma to soften the change in bandwidth at the boundary.
        low = before_ui.copy()
        composite.apply(low)
        cv2.resize(cv2.cvtColor(_pixels(low), cv2.COLOR_BGR2YCrCb), SIZE,
                   dst=self.ycc, interpolation=cv2.INTER_LINEAR)
        raw = _pixels(self.picture)
        fine = cv2.cvtColor(raw, cv2.COLOR_BGRA2GRAY)
        cv2.filter2D(fine, -1, composite.y, dst=self.temp, borderType=cv2.BORDER_REPLICATE)
        coarse = cv2.extractChannel(self.ycc, 0)
        cv2.addWeighted(self.temp, 0.8, coarse, 0.2, 0, dst=self.temp)
        cv2.insertChannel(self.temp, self.ycc, 0)
        cv2.cvtColor(self.ycc, cv2.COLOR_YCrCb2BGR, dst=raw, dstCn=4)

    def prepare(self, layer, background, before_ui, final, composite, movie=None, veil=None):
        # Compare before filtering, including the cursor and any notifications.
        # Protect their complete 480p signal, including the RCA colour fringe.
        delta = cv2.absdiff(_pixels(before_ui), _pixels(final))
        clean = cv2.inRange(delta, (0, 0, 0, 0), (0, 0, 0, 255))
        clean = cv2.erode(clean, _SUPPORT)
        self.mask = cv2.resize(clean, SIZE, interpolation=cv2.INTER_NEAREST)

        key = (layer.revision, composite.level)
        if (movie is not None or self.key != key
                or cv2.norm(_pixels(background), _pixels(self.background), cv2.NORM_INF)):
            self.background = background
            pose = layer.pose_960
            self.coverage = cv2.dilate(cv2.extractChannel(pose, 3), _SUPPORT)
            cv2.resize(_pixels(background), SIZE, dst=_pixels(self.picture),
                       interpolation=cv2.INTER_NEAREST)
            sprite = pygame.image.frombuffer(pose, SIZE, "BGRA")
            self.picture.blit(sprite, (0, 0), special_flags=pygame.BLEND_PREMULTIPLIED)
            if movie is not None:
                # Sample the movie once on the background grid, including
                # its viewport clipping and alpha. Never decode it twice.
                surface, destination = movie
                movie_stage = pygame.Surface(layer.stage.get_size(), pygame.SRCALPHA)
                movie_stage.blit(surface, destination)
                small = pygame.transform.scale(movie_stage, background.get_size())
                self.picture.blit(pygame.transform.scale(small, SIZE), (0, 0))
            # Filter the unobscured scene once. A uniform fade commutes
            # with the linear RCA kernels and need not invalidate the cache.
            low = before_ui
            if veil is not None:
                low = pygame.Surface(background.get_size(), 0, 32)
                cv2.resize(_pixels(self.picture), low.get_size(), dst=_pixels(low),
                           interpolation=cv2.INTER_AREA)
            self._filter(low, composite)
            self.key = key if movie is None else None
        self.visible = self.picture
        if veil is not None:
            color, alpha = veil
            if self.faded is None:
                self.faded = pygame.Surface(SIZE, 0, 32)
            self.visible = self.faded
            self.output.fill(color)
            t = alpha / 255.0
            cv2.addWeighted(_pixels(self.picture), 1-t, _pixels(self.output), t, 0,
                            dst=_pixels(self.faded))
        cv2.bitwise_and(self.mask, self.coverage, dst=self.mask)

    def overlay(self, classic):
        # Outside the silhouette use the original filtered 480p pixels exactly.
        cv2.resize(_pixels(classic), SIZE, dst=_pixels(self.output), interpolation=cv2.INTER_NEAREST)
        cv2.copyTo(_pixels(self.visible), self.mask, _pixels(self.output))
        return self.output

    def fit(self, classic, size):
        """Resample fine lines without changing the 480p text and background."""
        if size == SIZE:
            return self.overlay(classic)
        if self.scaled is None or self.scaled.get_size() != size:
            self.scaled = pygame.Surface(size, 0, 32)
        result = self.scaled
        if size == classic.get_size():
            # Each 480p pixel integrates exactly four samples. Uncovered
            # pixels are identical copies, so the HUD survives bit for bit.
            cv2.resize(_pixels(self.overlay(classic)), size, dst=_pixels(result),
                       interpolation=cv2.INTER_AREA)
            return result
        cv2.resize(_pixels(classic), size, dst=_pixels(result), interpolation=cv2.INTER_NEAREST)
        # A non-integral fullscreen scale would duplicate some fine strokes
        # and skip others with nearest sampling. Only interpolate the pose.
        fine = cv2.resize(_pixels(self.visible), size, interpolation=cv2.INTER_LINEAR)
        mask = cv2.resize(self.mask, size, interpolation=cv2.INTER_NEAREST)
        cv2.copyTo(fine, mask, _pixels(result))
        return result
