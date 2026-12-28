"""Horizontal luma and chroma filtering for a 640x480 pygame display."""
import numpy as np

try:
    import cv2
except (ImportError, OSError):
    cv2 = None


class Composite:
    def __init__(self, level=3):
        self.level = level
        self._opencv = cv2
        luma, chroma = {
            1: ([0, 1, 14, 1, 0], [0, 1, 2, 4, 5, 3, 1, 0, 0]),
            2: ([0, 2, 11, 3, 0], [1, 2, 3, 4, 3, 2, 1, 0, 0]),
            3: ([1, 3, 8, 3, 1], [2, 3, 4, 3, 2, 1, 1, 0, 0]),
            # At 1:1 there is no desktop enlargement of the colour trail.
            # Broaden chroma more than luma, without another filtering pass.
            4: ([1, 4, 6, 4, 1], [4, 3, 3, 2, 1, 1, 1, 1, 0]),
        }[level]
        if self._opencv is None:
            self.y = luma
            self.c = chroma
            self.padded = np.empty((480, 648), np.int16)
            self.acc = np.empty((480, 640), np.int16)
            self._previous = None
            self._filtered = np.empty((480, 640, 4), np.uint8)
            return
        self.y = np.array(luma, np.float32)[None,:]/16
        self.c = np.array(chroma, np.float32)[None,:]/16
        self.ycc = np.empty((480,640,3),np.uint8)
        self.channels = tuple(np.empty((480,640),np.uint8) for _ in range(3))
        self.temp = np.empty((480,640),np.uint8)

    def apply(self, frame):
        if (frame.get_size() != (640, 480) or frame.get_pitch() != 2560
                or frame.get_masks() != (0xff0000, 0xff00, 0xff, 0)):
            raise ValueError("Expected opaque 640x480 BGRX surface")
        self.apply_bgrx(frame.get_view('0'))

    def apply_bgrx(self, buffer):
        """Filter a packed 640x480 opaque BGRX frame in place (pygame or Qt)."""
        raw = np.frombuffer(buffer, np.uint8).reshape(480,640,4)
        cv2 = self._opencv
        if cv2 is None:
            # Filtering is horizontal only. Reuse unchanged scanlines during
            # text reveal, cursor movement and static menu frames.
            pixels = raw.view(np.uint32).reshape(480, 640)
            if self._previous is None:
                self._previous = pixels.copy()
                self._filtered[:] = raw
                self._apply_numpy(self._filtered)
            else:
                changed = np.any(pixels != self._previous, axis=1)
                if changed.any():
                    rows = raw[changed]
                    self._apply_numpy(rows)
                    self._filtered[changed] = rows
                    self._previous[changed] = pixels[changed]
            raw[:] = self._filtered
            return
        cv2.cvtColor(raw, cv2.COLOR_BGR2YCrCb, dst=self.ycc)
        cv2.split(self.ycc,self.channels)
        for plane, kernel in zip(self.channels,(self.y,self.c,self.c)):
            cv2.filter2D(plane,-1,kernel,dst=self.temp,borderType=cv2.BORDER_REPLICATE)
            plane[:] = self.temp
        cv2.merge(self.channels,self.ycc)
        cv2.cvtColor(self.ycc, cv2.COLOR_YCrCb2BGR, dst=raw, dstCn=4)

    def _filter(self, plane, weights):
        # Replicate boundary pixels without sampling across scanlines.
        radius = len(weights) // 2
        padded = self.padded[:len(plane), :640 + 2 * radius]
        acc = self.acc[:len(plane)]
        padded[:, :radius] = plane[:, :1]
        padded[:, radius:-radius] = plane
        padded[:, -radius:] = plane[:, -1:]
        acc.fill(0)
        for offset, weight in enumerate(weights):
            if weight:
                acc += padded[:, offset:offset + 640] * weight
        # The kernels sum to 16. Round halfway values to even like filter2D.
        return np.rint(acc * np.float32(1 / 16)).astype(np.int32)

    def _apply_numpy(self, raw):
        # Use the same 14-bit fixed-point YCrCb conversion as OpenCV.
        b, g, r = raw[:, :, :3].transpose(2, 0, 1).astype(np.int32, order="C")
        y = (4899 * r + 9617 * g + 1868 * b + 8192) >> 14
        cr = np.clip(((r - y) * 11682 + 8192) >> 14, -128, 127)
        cb = np.clip(((b - y) * 9241 + 8192) >> 14, -128, 127)
        y = self._filter(y, self.y)
        cr = self._filter(cr, self.c)
        cb = self._filter(cb, self.c)
        raw[:, :, 0] = np.clip(y + ((29049 * cb + 8192) >> 14), 0, 255)
        raw[:, :, 1] = np.clip(y + ((-11698 * cr - 5636 * cb + 8192) >> 14), 0, 255)
        raw[:, :, 2] = np.clip(y + ((22987 * cr + 8192) >> 14), 0, 255)
        raw[:, :, 3] = 255
