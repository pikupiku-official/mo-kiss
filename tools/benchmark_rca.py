"""Benchmark the same RCA pass used by the game against the approved previews."""
import sys
from pathlib import Path

import numpy as np
import pygame

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.runtime.composite import Composite


def benchmark():
    """Measure the incremental cost between the two presentation scales."""
    import base64
    import io
    import json
    from time import perf_counter_ns

    html = (Path(__file__).resolve().parents[1] / "docs/RCA比較.html").read_text("utf-8")
    samples = json.JSONDecoder().raw_decode(html.split("const frames=", 1)[1])[0]
    def image(url):
        return pygame.image.load(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))

    target = pygame.Surface((640, 480), depth=32)
    sources = [image(row[0]) for row in samples]
    virtual = [pygame.transform.scale(src, (1440, 1080)) for src in sources]
    for level in range(4):
        effect = Composite(level) if level else None
        for src, row in zip(sources, samples):
            target.blit(src, (0, 0))
            if effect:
                effect.apply(target)
            expected = image(row[level])
            if pygame.image.tobytes(target, "RGB") != pygame.image.tobytes(expected, "RGB"):
                raise AssertionError(f"Preview mismatch at level {level}")
        total, post = [], []
        for i in range(140):
            start = perf_counter_ns()
            pygame.transform.scale(virtual[i % len(virtual)], target.get_size(), target)
            t = perf_counter_ns()
            if effect:
                effect.apply(target)
            end = perf_counter_ns()
            pygame.transform.scale(target, (1280, 960))
            if i >= 20:
                total.append((perf_counter_ns() - start) / 1e6)
                post.append((end - t) / 1e6)
        print("ABCD"[level], "filter median/p95 ms", np.percentile(post, [50, 95]).round(3),
              "with scaling", np.percentile(total, [50, 95]).round(3))


if __name__ == "__main__":
    benchmark()

