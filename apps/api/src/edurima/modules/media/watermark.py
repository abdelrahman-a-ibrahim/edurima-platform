"""The invisible forensic watermark (#165): one hidden bit per segment.

Every six-second segment exists twice. Both show the same picture plus a very
faint, blurred pattern of lighter and darker areas: version A adds it, version B
subtracts it. The pattern fades in and out inside the segment, so nothing jumps
where two segments meet. The strongest change is ``LEVELS`` of 255 brightness
levels.

Which version a viewer gets for each segment comes from their account id and a
secret of the video (``mark_key``), so nothing has to be stored per viewer. A
leaked copy shows the same sequence again. The sequences are long and random:
many segments may be unreadable, and the right account still stands out. That is
the error correction, and a mix of two viewers' copies points at both.

Pure calculations; ``transcoding`` applies the pattern and ``edurima.trace``
finds it again.
"""

import math
from hashlib import shake_256
from uuid import UUID

# The pattern is computed this small and enlarged smoothly by ffmpeg.
GRID_WIDTH, GRID_HEIGHT = 64, 36
# Random light and dark areas across and down: large ones survive a phone camera.
_CELLS_X, _CELLS_Y = 8, 5
# Strongest change of the picture, in brightness levels.
LEVELS = 1
# Steps in which the pattern fades in and out during one segment.
STEPS = 12
# Version B's segments sit next to version A's ("seg_00000.ts") under this name.
A_NAME, B_NAME = "seg_", "alt_"


def variants(mark_key: bytes, user_id: UUID, count: int) -> list[bool]:
    """For each of ``count`` segments, whether this viewer gets version B."""
    stream = shake_256(b"viewer" + mark_key + user_id.bytes).digest((count + 7) // 8)
    return [bool(stream[i // 8] >> (i % 8) & 1) for i in range(count)]


def fade(position: float) -> float:
    """Strength of the pattern at a point of the segment (0 to 1): 0 at both ends."""
    return math.sin(math.pi * position) ** 2


def pattern(mark_key: bytes) -> list[float]:
    """The video's own pattern, row by row, from -1 to 1 with an average of zero."""
    seed = shake_256(b"pattern" + mark_key).digest(_CELLS_X * _CELLS_Y)
    # As many light as dark cells, in a secret order.
    order = sorted(range(len(seed)), key=lambda i: (seed[i], i))
    cells = [0.0] * len(seed)
    for rank, cell in enumerate(order):
        cells[cell] = 1.0 if rank % 2 else -1.0

    def at(x: float, y: float) -> float:
        """Blend the four nearest cells, with soft transitions."""
        cx = min(max(x * _CELLS_X - 0.5, 0), _CELLS_X - 1.001)
        cy = min(max(y * _CELLS_Y - 0.5, 0), _CELLS_Y - 1.001)
        ix, iy = int(cx), int(cy)
        fx, fy = (0.5 - math.cos(math.pi * f) / 2 for f in (cx - ix, cy - iy))
        rows = [cells[(iy + r) * _CELLS_X + ix : (iy + r) * _CELLS_X + ix + 2] for r in (0, 1)]
        top, bottom = (a + (b - a) * fx for a, b in rows)
        return top + (bottom - top) * fy

    values = [
        at((x + 0.5) / GRID_WIDTH, (y + 0.5) / GRID_HEIGHT)
        for y in range(GRID_HEIGHT)
        for x in range(GRID_WIDTH)
    ]
    average = sum(values) / len(values)
    peak = max(abs(v - average) for v in values)
    return [(v - average) / peak for v in values]


def pattern_frames(mark_key: bytes, *, inverted: bool) -> bytes:
    """One segment of small yuv420p pictures: grey, lighter or darker by the pattern.

    Full strength here is 100 levels, so enlarging keeps the shape smooth;
    ``GAIN`` brings it down to ``LEVELS`` afterwards.
    """
    shape = pattern(mark_key)
    sign = -1 if inverted else 1
    colour = bytes([128]) * (GRID_WIDTH * GRID_HEIGHT // 2)
    frames = []
    for step in range(STEPS):
        strength = 100 * sign * fade((step + 0.5) / STEPS)
        frames.append(bytes(round(128 + strength * v) for v in shape) + colour)
    return b"".join(frames)


GAIN = LEVELS / 100


# --- Finding it again -------------------------------------------------------------------
Frames = list[bytes]


def _signal(leaked: bytes, original: bytes, shape: list[float]) -> float:
    """How much of the pattern one leaked picture has on top of the original.

    A screen or a camera changes brightness and contrast, so the original is
    first fitted to the leaked picture; what it can't explain is compared with
    the pattern.
    """
    n = len(shape)
    mean_l, mean_o = sum(leaked) / n, sum(original) / n
    spread = sum((o - mean_o) ** 2 for o in original)
    # The part of the pattern that looks like the picture itself says nothing.
    overlap = 0.0
    contrast = 1.0
    if spread > n:
        overlap = sum((o - mean_o) * p for o, p in zip(original, shape, strict=True)) / spread
        contrast = (
            sum((o - mean_o) * (x - mean_l) for o, x in zip(original, leaked, strict=True)) / spread
        )
    size = found = 0.0
    for x, o, p in zip(leaked, original, shape, strict=True):
        clean = p - overlap * (o - mean_o)
        found += ((x - mean_l) - contrast * (o - mean_o)) * clean
        size += clean * clean
    return found / size if size else 0.0


def find_start(leaked: Frames, original: Frames) -> int:
    """Where in the original the leaked copy begins, in frames, from when pictures change.

    Negative when the recorder was running before the video: the copy then opens
    with something else.
    """

    def changes(frames: Frames) -> list[float]:
        """How different each picture is from the one before, without its average."""
        steps = [
            math.log1p(sum(abs(a - b) for a, b in zip(x, y, strict=True)) / len(x))
            for x, y in zip(frames[1:], frames, strict=False)
        ]
        average = sum(steps) / len(steps)
        return [s - average for s in steps]

    if min(len(leaked), len(original)) < 2:
        return 0
    ours, theirs = changes(original), changes(leaked)
    # At least half of the shorter one must lie on the other.
    least = min(len(ours), len(theirs)) // 2

    def agreement(at: int) -> float:
        """How well the changes fall on each other at this start."""
        pairs = zip(ours[max(at, 0) :], theirs[max(-at, 0) :], strict=False)
        return sum(a * b for a, b in pairs)

    return max(range(least - len(theirs), len(ours) - least + 1), key=agreement)


def read_marks(leaked: Frames, original: Frames, start: int, mark_key: bytes) -> dict[int, float]:
    """The hidden bit of every readable segment: below zero is A... above zero is B.

    Both videos are given as small grey pictures, ``STEPS`` per segment. The size
    of a number says how clear the bit is.
    """
    shape = pattern(mark_key)
    weights = [fade((step + 0.5) / STEPS) for step in range(STEPS)]
    signals: dict[int, dict[int, float]] = {}
    for i, picture in enumerate(leaked):
        at = start + i
        if 0 <= at < len(original):
            segment, step = divmod(at, STEPS)
            signals.setdefault(segment, {})[step] = _signal(picture, original[at], shape)
    marks = {}
    for segment, steps in signals.items():
        # A piece of a segment at either end of the copy is not worth guessing.
        if len(steps) < STEPS * 3 // 4:
            continue
        # The middle against the ends: a stain on the lens or a darker corner of the
        # screen is the same in both and cancels out.
        average = sum(weights[s] for s in steps) / len(steps)
        marks[segment] = -sum((weights[s] - average) * value for s, value in steps.items())
    # One loud segment must not outvote the rest.
    typical = sorted(abs(m) for m in marks.values())[len(marks) // 2] if marks else 0.0
    if not typical:
        return {}
    return {k: max(-2.0, min(2.0, m / typical)) for k, m in marks.items()}


def score(marks: dict[int, float], mark_key: bytes, user_id: UUID) -> float:
    """How well a viewer's sequence fits: about 0 for others, sqrt(segments) at best.

    For someone who did not leak the copy it behaves like a standard normal
    number, so ``chance`` can say how surprising the best score is.
    """
    if not marks:
        return 0.0
    theirs = variants(mark_key, user_id, max(marks) + 1)
    total = sum(mark if theirs[k] else -mark for k, mark in marks.items())
    return total / math.sqrt(sum(mark * mark for mark in marks.values()))


def chance(best: float, accounts: int) -> float:
    """Probability that the best of ``accounts`` innocent viewers scores this high."""
    return min(1.0, accounts * math.erfc(best / math.sqrt(2)) / 2)
