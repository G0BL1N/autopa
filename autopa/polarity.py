# autopa - load-cell direction detection
#
# Copyright (C) 2026  autopa contributors
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later)
# license.
#
# Whether raw counts rise or fall during extrusion depends on how the cell is
# wired and mounted, and Klipper's sensor_orientation only flips grams, not
# counts. The estimators need "more extrusion force -> larger", so the direction
# is read from the samples themselves: we commanded the extrusion, so we know
# when the melt pressure must be high and when it must be low. (Pressing on the
# nozzle by hand is no guide: that can load the cell the opposite way.) Pure
# function of (samples, meta), so a saved capture replays the same way.
import numpy as np

COUNTS_RISE = 1.      # counts go up during extrusion
COUNTS_FALL = -1.     # counts go down during extrusion

# Used when the samples don't settle it.
DEFAULT_DIRECTION = COUNTS_FALL

# Every cycle/pulse votes; a direction is accepted only on a clear majority.
MIN_VOTES = 3
MIN_AGREEMENT = 0.8


def _pressure_windows(meta):
    # Yield ((lo, hi) low pressure, (lo, hi) high pressure) in absolute sample
    # time, one pair per cycle/pulse. Each pair is close together in time, so
    # slow drift of the cell cancels out. Captures without the timing metadata
    # (early development ones) yield nothing.
    if meta.get('transitions') and meta.get('t0') is not None:       # sweep
        t0 = meta['t0']
        for rising, falling in meta['transitions']:
            for r, f in zip(rising, falling):
                half = 0.5 * (f - r)
                # end of the slow leg vs second half of the fast leg
                yield (t0 + r - half, t0 + r), (t0 + f - half, t0 + f)
    elif meta.get('stops') and meta.get('off'):                      # decay
        off = meta['off']
        for st in meta['stops']:
            # settled tail after the stop vs the last moments of the pulse
            yield (st + off - 0.1, st + off), (st - 0.05, st)


def detect_direction(arr, meta):
    """Return (direction, clear): COUNTS_RISE or COUNTS_FALL, and whether the
    samples settled it (False => DEFAULT_DIRECTION was assumed)."""
    if not len(arr):
        return DEFAULT_DIRECTION, False
    t, counts = arr[:, 0], arr[:, 2]
    votes = []
    for low, high in _pressure_windows(meta):
        a, b = np.searchsorted(t, low)
        c, d = np.searchsorted(t, high)
        if b > a and d > c:
            votes.append(np.sign(np.median(counts[c:d])
                                 - np.median(counts[a:b])))
    if len(votes) >= MIN_VOTES:
        for direction in (COUNTS_RISE, COUNTS_FALL):
            if np.mean(np.asarray(votes) == direction) >= MIN_AGREEMENT:
                return direction, True
    return DEFAULT_DIRECTION, False


def push_force(arr, meta):
    """Tare-relative raw counts, oriented so that extrusion force -> larger."""
    direction, _ = detect_direction(arr, meta)
    return direction * (arr[:, 2] - arr[:, 3])


def describe(direction, clear):
    """One console line about the direction."""
    if not clear:
        return ("load cell direction unclear: extrusion made no consistent "
                "change in the counts; assumed they fall")
    return ("load cell direction: counts %s during extrusion (auto-detected)"
            % ("rise" if direction == COUNTS_RISE else "fall"))
