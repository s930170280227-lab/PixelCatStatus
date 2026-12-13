"""Plan LCD writes based on the colors that can actually be displayed.

Rectangles are half-open. The shadow buffer must be updated only for rectangles
actually sent, so small ignored changes can accumulate and eventually be sent.
"""
import numpy as np


def changed_rectangles(previous, current, tile=16, max_width=64, max_height=32,
                       tolerance=0, exact_top=0):
    if previous.size != current.size:
        return [(0, 0, *current.size)]
    a = np.asarray(previous.convert('RGB')).astype(np.int16)
    b = np.asarray(current.convert('RGB')).astype(np.int16)
    # Match the device's RGB565 quantization, not the GIF's 24-bit RGB noise.
    a = (a >> [3, 2, 3]) << [3, 2, 3]
    b = (b >> [3, 2, 3]) << [3, 2, 3]
    delta = np.max(np.abs(a - b), axis=2)
    mask = delta > tolerance
    if exact_top:
        mask[:exact_top] = delta[:exact_top] > 0
    if not mask.any():
        return []
    height, width = mask.shape
    # Merge horizontal dirty tiles, then adjacent rows with identical spans.
    rects = []
    active = {}
    for y in range(0, height, tile):
        row = mask[y:y+tile]
        spans = []
        start = None
        for x in range(0, width + tile, tile):
            dirty = x < width and row[:, x:x+tile].any()
            if dirty and start is None:
                start = x
            elif not dirty and start is not None:
                spans.append((start, min(x, width)))
                start = None
        next_active = {}
        for x0, x1 in spans:
            key = (x0, x1)
            old = active.pop(key, None)
            next_active[key] = (x0, old[1] if old else y, x1, min(y+tile, height))
        rects.extend(active.values())
        active = next_active
    rects.extend(active.values())
    result = []
    for x0, y0, x1, y1 in rects:
        for y in range(y0, y1, max_height):
            for x in range(x0, x1, max_width):
                # Tighten each block to its real changed pixels.
                yy, xx = np.nonzero(mask[y:min(y+max_height,y1), x:min(x+max_width,x1)])
                if len(xx):
                    result.append((x+int(xx.min()), y+int(yy.min()),
                                   x+int(xx.max())+1, y+int(yy.max())+1))
    # When almost the entire screen changes, a single bitmap avoids numerous
    # command headers and repeated region setup. This is not an atomic swap.
    # For sparse animation prefer local writes to avoid sweeping the background.
    cost = sum(2*(x1-x0)*(y1-y0)+64 for x0,y0,x1,y1 in result)
    if cost >= 0.85 * (2*width*height+64):
        # Dense animation still uses local writes: avoid a single continuous
        # top-to-bottom scan. Exact (e.g. status switch) may use one bitmap.
        if tolerance == 0:
            return [(0, 0, width, height)]
    # Most changed region first, not a fixed top-to-bottom tile sweep.
    result.sort(key=lambda r: -int(mask[r[1]:r[3], r[0]:r[2]].sum()))
    return result
