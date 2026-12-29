from subprocess import check_output
from time import sleep

from cv2 import IMREAD_COLOR, IMREAD_UNCHANGED, TM_SQDIFF, imdecode, imread
from cv2 import matchTemplate as match_template
from cv2 import minMaxLoc as min_max_loc
from numpy import frombuffer, ndarray, uint8

REGION = (528, 828, 191, 183)
TARGET_X = 623


def screenshot() -> ndarray:
    cmd = ["grim", "-s", "1", "-t", "ppm"]
    x, y, w, h = REGION
    cmd += ["-g", f"{x},{y} {w}x{h}"]
    data = imdecode(frombuffer(check_output([*cmd, "-"]), uint8), IMREAD_COLOR)
    assert data is not None
    return data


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


templates = [load_template("k1.png"), load_template("k2.png")]

while True:
    screen = screenshot()
    if any(match_target(screen, t) for t in templates):
        print("press")
        check_output(["ydotool", "key", "--key-delay", "30", "57:1", "57:0"])
        sleep(0.05)
    else:
        sleep(0.01)
