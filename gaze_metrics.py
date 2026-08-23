"""Turns a stream of gaze points into reading-behaviour metrics.

Design note: webcam gaze estimation carries roughly +/-150 px of vertical
error and +/-80 px horizontal. Every threshold here sits above that noise
floor. Thresholds tuned to real eye-tracker literature would fire on
jitter and report constant struggle.

This module deliberately reports raw metrics only. Scoring happens in the
browser, where each reading window can be compared against the reader's
own captured baseline rather than against absolute constants.
"""

import time
from collections import deque

# Fixation clustering
FIXATION_RADIUS = 100      # px - points within this join the current fixation
MIN_FIXATION_MS = 120      # anything shorter is a saccade, not a fixation
MAX_FIXATION_MS = 1000     # force a split past this; see note below
WINDOW_SECONDS = 14        # rolling analysis window

# Why MAX_FIXATION_MS exists: a struggling reader makes short saccades,
# often shorter than FIXATION_RADIUS. Without a cap, consecutive
# fixations merge into one endless cluster and the window never
# accumulates enough fixations to analyse - meaning struggle becomes
# invisible exactly when it matters most.

# Behaviour thresholds
LONG_FIXATION_MS = 450     # above this counts as a laboured fixation
REGRESSION_DX = -120       # backward jump within a line
REGRESSION_DY = -230       # jump back up to an earlier line
SAME_LINE_DY = 170         # vertical tolerance for "still on the same line"
FORWARD_LINE_DY = 50       # moved down by more than this = advanced a line

# SAME_LINE_DY must sit above the vertical noise floor (~150 px) or an
# in-line backtrack is misread as a line change and never counted.
# REGRESSION_DY must sit above it too, or noise alone reports constant
# regressions - the failure that made an earlier version of this system
# report 59% regressions from a reader who was not struggling at all.

MIN_FIXATIONS = 5          # below this the window is not yet meaningful


def _slope(times, values):
    """Least-squares slope of values against times.

    Far more robust than comparing the first and last samples, which a
    single noisy endpoint can dominate entirely.
    """
    n = len(times)
    if n < 3:
        return 0.0

    mean_t = sum(times) / n
    mean_v = sum(values) / n

    numerator = sum((t - mean_t) * (v - mean_v) for t, v in zip(times, values))
    denominator = sum((t - mean_t) ** 2 for t in times)

    if denominator < 1e-6:
        return 0.0
    return numerator / denominator


class ReadingMetrics:
    """Accumulates gaze points and reports reading-behaviour statistics."""

    def __init__(self):
        self.fixations = deque()
        self._current = None

    def reset(self):
        self.fixations.clear()
        self._current = None

    def add_point(self, x, y, now=None):
        now = now if now is not None else time.time()

        if self._current is None:
            self._current = {"x": x, "y": y, "n": 1, "start": now, "end": now}
            return

        cx, cy = self._current["x"], self._current["y"]
        distance = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5

        too_long = (now - self._current["start"]) * 1000 > MAX_FIXATION_MS

        if distance <= FIXATION_RADIUS and not too_long:
            # Extend the current fixation, updating its running centroid.
            n = self._current["n"] + 1
            self._current["x"] = cx + (x - cx) / n
            self._current["y"] = cy + (y - cy) / n
            self._current["n"] = n
            self._current["end"] = now
        else:
            self._close_fixation()
            self._current = {"x": x, "y": y, "n": 1, "start": now, "end": now}

        self._expire(now)

    def _close_fixation(self):
        f = self._current
        if f is None:
            return
        duration_ms = (f["end"] - f["start"]) * 1000
        if duration_ms >= MIN_FIXATION_MS:
            self.fixations.append({
                "x": f["x"], "y": f["y"],
                "start": f["start"], "end": f["end"],
                "duration_ms": duration_ms,
            })

    def _expire(self, now):
        cutoff = now - WINDOW_SECONDS
        while self.fixations and self.fixations[0]["end"] < cutoff:
            self.fixations.popleft()

    def compute(self):
        """Returns raw reading metrics for the current rolling window."""
        fixations = list(self.fixations)

        if len(fixations) < MIN_FIXATIONS:
            return {
                "ready": False,
                "fixation_count": len(fixations),
                "mean_fixation_ms": 0,
                "long_ratio": 0.0,
                "regression_rate": 0.0,
                "progress_px_s": 0.0,
            }

        durations = [f["duration_ms"] for f in fixations]
        mean_duration = sum(durations) / len(durations)
        long_ratio = sum(1 for d in durations
                         if d > LONG_FIXATION_MS) / len(durations)

        regressions = 0
        transitions = 0
        for a, b in zip(fixations, fixations[1:]):
            transitions += 1
            dx = b["x"] - a["x"]
            dy = b["y"] - a["y"]

            if dy < REGRESSION_DY:
                # Hunted back up to an earlier line.
                regressions += 1
            elif dy < FORWARD_LINE_DY and abs(dy) < SAME_LINE_DY \
                    and dx < REGRESSION_DX:
                # Backtracked without advancing a line. The dy check
                # matters: a return sweep to the next line is also a big
                # leftward jump, and counting those would report every
                # fluent reader as constantly regressing.
                regressions += 1

        regression_rate = regressions / transitions if transitions else 0.0

        t0 = fixations[0]["start"]
        times = [f["start"] - t0 for f in fixations]
        ys = [f["y"] for f in fixations]
        progress = _slope(times, ys)

        return {
            "ready": True,
            "fixation_count": len(fixations),
            "mean_fixation_ms": round(mean_duration),
            "long_ratio": round(long_ratio, 3),
            "regression_rate": round(regression_rate, 3),
            "progress_px_s": round(progress, 1),
        }
