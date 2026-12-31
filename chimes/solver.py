# FULL VIBECLAUDED
"""Best input log for the "Бой курантов" (kurant) mini-game of the winter event, for a given seed.

Mirrors the game's simulation (town-*.js: J_ create, Z_ step, Y_ press, X_ wish) and the seeded
random from boards-*.js (mulberry32). Every note is pressed on its exact tick ("Точно!", 100 points),
the wish note is held to the end, there are no strays or misses, so nothing can score more.

Usage: python3 kurant_best.py <seed> [--no-release]
Prints the log in the format the client sends as `inputs` ("<ticks since last event><d|u>", comma
separated) and the score the simulation gives for it.
"""

import argparse
from random import randint

M = 0xFFFFFFFF

# --- constants from the bundle (kurant, board version 2)
FINAL = 80  # $_  the midnight strike
WISH = (34, 38)  # e1  beats of the wish note
WISH_SHARE = 0.6  # t1  share of the wish to hold
COMBO_STEP, COMBO_MAX = 10, 4  # n1, r1
TEMPO = [(0, 36), (16, 32), (48, 28), (64, 25)]  # i1  (from beat, ticks per beat)
STRIKES = [0, 4, 8, 16, 24, 32, 40, 48, 56, 64, 72, FINAL]  # a1
BELLS = [  # o1  (always, offbeats, pick)
    ([12, 14], [], 0),
    ([18, 20, 22, 26, 28, 30], [19, 21, 27, 29], 2),
    ([42, 44, 46], [43, 45], 1),
    ([50, 52, 54, 58, 60, 62], [49, 51, 53, 57, 59, 61], 4),
    ([66, 68, 70, 74, 75, 76, 77, 78, 79], [65, 67, 69, 71], 3)
]
WINDOW, PERFECT, GOOD = 9, 3, 6


def mulberry32(seed):
    t = (seed & M) or 1

    def imul(a, b):
        return (a * b) & M

    def rand():
        nonlocal t
        t = (t + 0x6D2B79F5) & M
        e = t
        e = imul(e ^ (e >> 15), e | 1)
        e ^= (e + imul(e ^ (e >> 7), e | 61)) & M
        return ((e ^ (e >> 14)) & M) / 4294967296

    return rand


def tick_of(beat):  # q_
    t = 170
    for i, (start, ticks) in enumerate(TEMPO):
        nxt = TEMPO[i + 1][0] if i + 1 < len(TEMPO) else float("inf")
        if beat > start or i == 0:
            t += (min(beat, nxt) - start) * ticks
    return t


LAST = tick_of(FINAL)  # s1


def create(seed):  # J_
    rand = mulberry32(seed)
    note = lambda kind, beat, end=None: {
        "kind": kind,
        "beat": beat,
        "at": tick_of(beat),
        "end": tick_of(beat if end is None else end),
        "judge": None
    }
    notes = [note("strike", b) for b in STRIKES]
    notes.append(note("burn", *WISH))
    for always, offbeats, pick in BELLS:
        pool = list(offbeats)
        picked = [pool.pop(int(rand() * len(pool))) for _ in range(pick)]
        notes += [note("bell", b) for b in always + picked]
    notes.sort(key=lambda n: n["at"])  # JS sort is stable, ticks are unique anyway
    return {
        "tick": 0,
        "notes": notes,
        "held": False,
        "burnt": 0,
        "combo": 0,
        "best": 0,
        "misses": 0,
        "strays": 0,
        "score": 0,
        "over": False
    }


def combo_mult(combo):  # c1
    return min(COMBO_MAX, 1 + combo // COMBO_STEP)


def near_wish(s, n):  # l1
    return n["kind"] == "burn" and n["at"] - WINDOW <= s["tick"] <= n["end"]


def press(s):  # Y_
    s["held"] = True
    best = -1
    for i, n in enumerate(s["notes"]):
        d = abs(s["tick"] - n["at"])
        if (
            n["judge"] is None
            and d <= WINDOW
            and (best < 0 or d < abs(s["tick"] - s["notes"][best]["at"]))
        ):
            best = i
    if best < 0:
        if any(near_wish(s, n) for n in s["notes"]):
            return
        s["combo"] = 0
        s["strays"] += 1
        s["score"] = max(0, s["score"] - 20)
        return
    n = s["notes"][best]
    a = abs(s["tick"] - n["at"])
    n["judge"] = "perfect" if a <= PERFECT else "good" if a <= GOOD else "late"
    s["combo"] += 1
    s["best"] = max(s["best"], s["combo"])
    base = {"perfect": 100 - 5 * a, "good": 60, "late": 30}[n["judge"]]
    kind = 5 if n["beat"] == FINAL else 2 if n["kind"] == "strike" else 1
    s["score"] += base * kind * combo_mult(s["combo"])


def wish(s):  # X_
    n = next(n for n in s["notes"] if n["kind"] == "burn")
    if s["held"] and n["at"] <= s["tick"] < n["end"]:
        s["burnt"] += 1
    if s["tick"] != n["end"]:
        return
    if s["burnt"] >= (n["end"] - n["at"]) * WISH_SHARE:
        s["score"] += 5 * s["burnt"]


def step(s, key):  # Z_
    if s["over"]:
        return
    s["tick"] += 1
    if key == "d":
        press(s)
    elif key == "u":
        s["held"] = False
    for n in s["notes"]:
        if n["judge"] is None and s["tick"] > n["at"] + WINDOW:
            n["judge"] = "miss"
            s["combo"] = 0
            s["misses"] += 1
    wish(s)
    if s["tick"] > LAST + WINDOW:
        s["over"] = True
        if s["misses"] == 0:
            s["score"] += 1000


def best_events(seed, release=True):
    """A press on every note's tick; the wish is held to its end; a release one tick after other presses."""
    events = {}
    for n in create(seed)["notes"]:
        events[n["at"]] = "d"
    if release:
        for n in create(seed)["notes"]:
            up = n["end"] if n["kind"] == "burn" else n["at"] + randint(1, 3)
            if up not in events:  # one event per tick
                events[up] = "u"
    return sorted(events.items())


def encode(events):  # boards-*.js a(): deltas between ticks
    out, last = [], 0
    for tick, key in events:
        out.append(f"{tick - last}{key}")
        last = tick
    return ",".join(out)


def replay(seed, events):  # boards-*.js s(): runs until the game is over
    s, keys = create(seed), dict(events)
    while not s["over"]:
        step(s, keys.get(s["tick"] + 1))
    return s


def solve(seed):
    events = best_events(seed)
    s = replay(seed, events)
    print(
        f"\nscore {s['score']}, notes {len(s['notes'])}, best combo {s['best']}, misses {s['misses']}, "
        f"strays {s['strays']}, wish held {s['burnt']} ticks, length {len(encode(events))} chars"
    )
    print(encode(events))
    return encode(events)


def is_lucky(seed):
    return replay(seed, best_events(seed))["score"] == 19640
