from subprocess import check_output
from time import sleep

from cv2 import IMREAD_COLOR, IMREAD_UNCHANGED, TM_SQDIFF, imdecode, imread
from cv2 import matchTemplate as match_template
from cv2 import minMaxLoc as min_max_loc
from numpy import frombuffer, ndarray, uint8

REGION = (850, 370, 400, 210)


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


def match_target(
    screen: ndarray, template: tuple[ndarray, ndarray], tx: int, ty: int
) -> bool:
    img, mask = template
    height, width = mask.shape
    # Search only around the target, so other targets cannot win the match
    left = tx - REGION[0] - width // 2 - 22
    top = ty - REGION[1] - height // 2 - 22
    area = screen[top : top + height + 2 * 22, left : left + width + 2 * 22]
    score = min_max_loc(match_template(area, img, TM_SQDIFF, mask=mask))[0]
    # Average color difference per opaque pixel, 0 = identical
    error = (max(score, 0) / (int(mask.sum()) * 3)) ** 0.5
    # print(f"x={tx} y={ty} error={error:.1f}")
    return error <= 5


templates = [load_template("m1.png"), load_template("m2.png")]
s_template = load_template("m3.png")
current = "a"

while True:
    screen = screenshot()
    spike = None
    for n, k, x, y in [
        ("a", 30, 900, 547),
        ("q", 16, 900, 420),
        ("o", 24, 1210, 420),
        ("l", 38, 1210, 547)
    ]:
        if current == n and match_target(screen, s_template, x, y):
            print("match spike on", n)
            spike = k
            continue

        if any(match_target(screen, t, x, y) for t in templates):
            spike = None
            print("match", n)
            current = n
            check_output(["ydotool", "key", "--key-delay", "30", f"{k}:1", f"{k}:0"])
            sleep(0.01)

    if spike:
        a = [16, 30, 24, 38]
        a.remove(spike)
        print("found spike - move to", a[0])
        check_output(["ydotool", "key", "--key-delay", "30", f"{a[0]}:1", f"{a[0]}:0"])

    sleep(0.005)

# A: 900 547
# Q: 900 420
# O: 1210 420
# L: 1210 547
