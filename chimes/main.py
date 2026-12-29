# mine.py edited by claude
from subprocess import check_output
from time import sleep

from cv2 import IMREAD_COLOR, IMREAD_UNCHANGED, TM_SQDIFF, imdecode, imread
from cv2 import matchTemplate as match_template
from cv2 import minMaxLoc as min_max_loc
from numpy import frombuffer, ndarray, uint8

REGION = (528, 828, 191, 183)
TARGET_X = 623


def press_space() -> None:
    # 57 = KEY_SPACE; the delay keeps the key down long enough for the game
    check_output(["ydotool", "key", "--key-delay", "30", "57:1", "57:0"])


def screenshot(region) -> ndarray:
    x, y, w, h = region
    data = check_output(["grim", "-s", "1", "-t", "ppm", "-g", f"{x},{y} {w}x{h}", "-"])
    img = imdecode(frombuffer(data, uint8), IMREAD_COLOR)
    assert img is not None
    return img


def load_template(path: str) -> tuple[ndarray, ndarray]:
    img = imread(path, IMREAD_UNCHANGED)
    assert img is not None, f"cannot read {path}"
    assert img.ndim == 3 and img.shape[2] == 4, f"{path} has no transparency"
    mask = (img[:, :, 3] > 250).astype(uint8)
    assert mask.any(), f"{path} has no opaque pixels"
    return img[:, :, :3], mask


def match_target(screen: ndarray, template: tuple[ndarray, ndarray]) -> bool:
    img, mask = template
    result = match_template(screen, img, TM_SQDIFF, mask=mask)
    score, _, (left, _), _ = min_max_loc(result)
    # Average color difference per opaque pixel, 0 = identical
    error = (max(score, 0) / (mask.sum() * 3)) ** 0.5
    x = REGION[0] + left + mask.shape[1] // 2
    # print(f"x={x} error={error:.1f}")
    return error <= 5 and abs(x - TARGET_X) <= 22


from statistics import median
from time import perf_counter, sleep

TARGET_X = 623
SEE_X = 734
TOLERANCE = 24
MAX_ERROR = 40
SPEED = 351  # px per second, 0 = measure and exit
LATENCY = 0.04  # seconds, tune this

templates = [load_template("k1.png"), load_template("k2.png")]
max_w = max(mask.shape[1] for _, mask in templates)


def strip(center: int, half: int) -> tuple[int, int, int, int]:
    return center - max_w // 2 - half, 828, max_w + half * 2, 183


def find_x(
    screen: ndarray, template: tuple[ndarray, ndarray], region_x: int
) -> int | None:
    img, mask = template
    score, _, (left, _), _ = min_max_loc(
        match_template(screen, img, TM_SQDIFF, mask=mask)
    )
    error = (max(score, 0) / (mask.sum() * 3)) ** 0.5
    return region_x + left + mask.shape[1] // 2 if error <= MAX_ERROR else None


from sys import argv

LATENCY = float(argv[1]) if len(argv) > 1 else 0.04

region = strip(690, 68)
arrivals = []

while True:
    started = perf_counter()
    screen = screenshot(region)
    now = perf_counter()
    found = [x for t in templates if (x := find_x(screen, t, region[0])) is not None]

    if found:
        x = min(found)
        # Too close to be a new bell: it is the one just pressed
        if not arrivals and x < TARGET_X + 40:
            continue
        arrivals.append(now + (x - TARGET_X) / SPEED)

    if not arrivals:
        continue

    # Median of all sightings cancels out timing noise
    press_at = median(arrivals) - LATENCY
    if press_at - perf_counter() < (now - started) * 1.3:
        sleep(max(0, press_at - perf_counter()))
        press_space()
        print(f"sightings={len(arrivals)}")
        arrivals.clear()
