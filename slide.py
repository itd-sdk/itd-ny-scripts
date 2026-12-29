# written by claude
# attempt to make macro for slide, but not so successful
import json
import sys
from pathlib import Path
from queue import Empty, SimpleQueue
from select import select
from subprocess import Popen, check_output
from threading import Event, Thread
from time import sleep, time

from cv2 import IMREAD_COLOR, imdecode
from evdev import InputDevice
from numpy import frombuffer, uint8

KEYBOARD = "/dev/input/by-path/platform-i8042-serio-0-event-kbd"
BAR = "244,127 315x9"  # Output of slurp
# Points just before the end of each segment, as a fraction of the bar width
SEGMENT_ENDS = [0.27, 0.505, 0.69, 0.865, 0.98]
CHECK = sys.argv[1:] == ["check"]
FOLDER = Path(sys.argv[1] if len(sys.argv) > 1 and not CHECK else "moves")
BEST, PREVIOUS, LAST = (FOLDER / f"{n}.json" for n in ("best", "previous", "last"))
CODES = {30, 32, 57}  # A, D, Space
PARTS = 5
RECORD = 2
RECORD_ALL = 3  # Key 2
BAD_LIMIT = 0.3  # A part slower than the best by more than this is bad
MIN_GAIN = 0.05  # Smaller improvements are just measurement noise
GAME = "waterfox"


def notify(text: str) -> None:
    print(text)
    Popen(["notify-send", "-t", "1500", "Macro", text])


def read_colors() -> list[tuple[int, int, int]]:
    cmd = ["grim", "-s", "1", "-t", "ppm", "-g", BAR, "-"]
    img = imdecode(frombuffer(check_output(cmd), uint8), IMREAD_COLOR)
    assert img is not None
    height, width = img.shape[:2]
    return [tuple(map(int, img[height // 2, int(width * p)])) for p in SEGMENT_ENDS]


def get_part(colors: list[tuple[int, int, int]]) -> int | None:
    # Colors are BGR
    filled = [b > 150 and g > 150 for b, g, _ in colors]
    count = sum(filled)
    empty_ok = all(b < 150 and b - r > 25 for b, _, r in colors[count:])
    if not all(filled[:count]) or not empty_ok:
        return None  # The bar is not visible
    return count + 1


def watch_focus(focus: Event) -> None:
    while True:
        window = json.loads(check_output(["hyprctl", "activewindow", "-j"]))
        if window.get("class") == GAME:
            focus.set()
        else:
            focus.clear()
        sleep(0.1)


def watch_bar(changes: SimpleQueue, focus: Event) -> None:
    current = candidate = None
    first_seen = last_visible = 0.0
    while True:
        part = get_part(read_colors()) if focus.is_set() else None
        now = time()
        if part is None:
            candidate = None
            # Ignore short flashes that hide the bar
            if current is not None and now - last_visible > 0.3:
                if current == PARTS:
                    changes.put((PARTS + 1, last_visible))
                current = None
        else:
            last_visible = now
            if part == current:
                candidate = None
            elif part != candidate:
                candidate, first_seen = part, now
            else:
                # Confirmed twice, but timing uses the first sighting
                current, candidate = part, None
                changes.put((part, first_seen))
        sleep(0.002)


class Macro:
    def __init__(self) -> None:
        self.best = json.loads(BEST.read_text()) if BEST.exists() else None
        self.record_next = False  # Start recording when the next part begins
        self.active = False
        self.recording = False
        self.part = 0
        self.base = 0.0  # Start time of the current part
        self.run = []  # Finished parts of the current run
        self.events = []
        self.queue = []
        self.down = set()  # Keys physically held by the user
        self.held = set()  # Keys held by the replay
        self.record_from = 0  # First recorded part of the current run
        self.record_all = False  # Record the next game from part 1

    def send(self, code: int, value: int) -> None:
        if (code in self.held) == bool(value):
            return
        check_output(["ydotool", "key", "--key-delay", "0", f"{code}:{value}"])
        if value:
            self.held.add(code)
        else:
            self.held.discard(code)

    def stop_replay(self, keep: set[int] = frozenset()) -> None:
        self.queue = []
        for code in self.held - keep:
            self.send(code, 0)

    def end_part(self, now: float) -> bool:
        duration = now - self.base
        events = [e for e in self.events if e[0] < duration]
        self.run.append({"time": duration, "events": events})
        text = f"Part {self.part}: {duration:.2f} s"
        if self.best is None:
            notify(text)
            return True

        diff = duration - self.best[self.part - 1]["time"]
        text += f" ({diff:+.2f})"
        if diff <= BAD_LIMIT:
            notify(text)
            return True
        if self.recording:
            notify(f"{text}, too slow")
            self.finish()
        else:
            # Recording after a failed replay would start from a wrong position
            notify(f"{text}, replay went wrong, run ignored")
            self.stop_replay()
            self.active = False
        return False

    def start_part(self, part: int, now: float) -> None:
        if part == 1:
            # The bar can flicker while loading, which starts part 1 twice
            restarted = self.active and self.part == 1 and self.recording
            if restarted or self.record_all:
                self.record_next = True
            self.record_all = False
            self.run = []
            self.active = True
            self.recording = False
        elif self.active and part == self.part + 1:
            if not self.end_part(now):
                return
        else:
            return

        if part > PARTS:
            self.finish()
            return

        self.part = part
        self.base = now
        missing = self.best is None or self.best[part - 1]["events"] is None
        # Once recording starts it continues until a bad part or the end
        if missing or self.record_next:
            if not self.recording:
                self.record_from = part
            self.recording = True
            self.record_next = False
        if self.recording:
            self.stop_replay()
            self.events = [[0, code, 1] for code in self.down]
            notify(f"Your turn: part {part}")
        else:
            self.events = self.best[part - 1]["events"]
            # Keys held across the border must not be released and pressed again
            self.stop_replay(keep={c for t, c, v in self.events if t == 0 and v})
            self.queue = [(now + t, c, v) for t, c, v in self.events]
            print(f"Replaying part {part}")
            if part < PARTS and self.best[part]["events"] is None:
                notify(f"Get ready, you ride from part {part + 1}")

    def save(self, run: list[dict]) -> None:
        # Only complete runs are worth keeping as a backup
        if self.best and all(p["events"] is not None for p in self.best):
            BEST.replace(PREVIOUS)
        BEST.write_text(json.dumps(run))
        self.best = run

    def finish(self) -> None:
        self.stop_replay()
        self.active = False
        total = sum(p["time"] for p in self.run)
        if not self.recording:
            notify(f"Replay finished: {total:.2f} s")
            return

        LAST.write_text(json.dumps(self.run))
        if self.best is None:
            self.save(self.run)
            notify(f"First run saved: {total:.2f} s")
            return

        first = good = self.record_from - 1
        while (
            good < len(self.run)
            and self.run[good]["time"] - self.best[good]["time"] <= BAD_LIMIT
        ):
            good += 1
        new = self.run[first:good]
        gain = sum(p["time"] for p in self.best[first:good]) - sum(
            p["time"] for p in new
        )
        was_missing = self.best[first]["events"] is None
        if not new or (gain < MIN_GAIN and not was_missing):
            notify("No improvement, nothing changed")
            return

        # Dropped parts keep their time as the target to beat
        dropped = [{"time": p["time"], "events": None} for p in self.best[good:]]
        self.save(self.best[:first] + new + dropped)
        if dropped:
            notify(f"Saved up to part {good}, next run you ride from {good + 1}")
        else:
            notify(f"New best: {total:.2f} s")

    def handle(self, code: int, value: int, now: float) -> None:
        if code in CODES:
            if value:
                self.down.add(code)
            else:
                self.down.discard(code)
            if self.active and self.recording:
                self.events.append([max(0, now - self.base), code, value])
        elif value != 1:
            return
        elif code == RECORD:
            self.record_next = not self.record_next
            next_part = self.part % PARTS + 1 if self.active else 1
            if self.record_next:
                notify(f"Will record from part {next_part}")
            else:
                notify("Recording canceled")
        elif code == RECORD_ALL:
            self.record_next = False
            untouched = len(self.queue) == len(self.events)
            if self.active and self.part == 1 and not self.recording and untouched:
                self.stop_replay()
                self.recording = True
                self.record_from = 1
                self.events = [[max(0, now - self.base), c, 1] for c in self.down]
                notify("Recording part 1 now")
            else:
                self.record_all = True
                notify("Will record from part 1 in the next game")

    def tick(self) -> None:
        while self.queue and time() >= self.queue[0][0]:
            _, code, value = self.queue.pop(0)
            self.send(code, value)


if CHECK:
    while True:
        colors = read_colors()
        print("part:", get_part(colors), "BGR:", colors)
        sleep(0.3)

FOLDER.mkdir(parents=True, exist_ok=True)
device = InputDevice(KEYBOARD)
macro = Macro()
changes = SimpleQueue()
# Screenshots are slow, so a separate thread keeps them from delaying the replay
focus = Event()
Thread(target=watch_focus, args=(focus,), daemon=True).start()
Thread(target=watch_bar, args=(changes, focus), daemon=True).start()
print("1-5 improve from part, 9 cancel run, 0 only replay")

try:
    while True:
        if macro.active and not focus.is_set():
            macro.stop_replay()
            macro.active = False
            notify("Game lost focus, run ignored")
        if select([device], [], [], 0.001)[0]:
            for e in device.read():
                if e.type == 1 and e.value != 2:
                    macro.handle(e.code, e.value, e.timestamp())
        try:
            macro.start_part(*changes.get_nowait())
        except Empty:
            pass
        macro.tick()
except KeyboardInterrupt:
    macro.stop_replay()
