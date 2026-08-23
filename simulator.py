"""Synthetic gaze source for running the system without a webcam.

Generates a plausible reading scanpath: fixations along a line, saccades
rightwards, return sweeps to the next line down, plus the +/-150 px noise
a real webcam pipeline carries. Two profiles are modelled - fluent
reading and laboured reading - so the whole adaptation loop can be
exercised and demonstrated on a machine with no camera attached.

Used by:  python gaze_server.py --simulate
"""

import math
import random
import time

# Geometry of the simulated reading column, in screen pixels.
COLUMN_LEFT = 520
COLUMN_RIGHT = 1400
FIRST_LINE_Y = 220
LINE_SPACING = 95
LINES_PER_SCREEN = 14

# Measurement noise. The real tracker averages six frames before mapping
# to screen coordinates, so its error is a slowly drifting bias rather
# than independent per-frame noise. Modelling it as white noise would
# shatter every fixation into single samples and make the two profiles
# indistinguishable - so the drift is a bounded random walk plus a small
# residual jitter.
DRIFT_STEP = 4.0           # px per sample of random-walk movement
DRIFT_LIMIT_X = 70
DRIFT_LIMIT_Y = 150
JITTER_X = 8
JITTER_Y = 14

PROFILES = {
    "fluent": {
        "fixation_ms": (190, 300),
        "saccade_px": (110, 170),
        "regression_chance": 0.10,
        "line_reread_chance": 0.02,
    },
    "laboured": {
        "fixation_ms": (380, 640),
        "saccade_px": (45, 95),
        "regression_chance": 0.38,
        "line_reread_chance": 0.18,
    },
}

# Seconds spent in each profile, cycled indefinitely.
SCHEDULE = [("fluent", 30), ("laboured", 50), ("fluent", 30)]


class GazeSimulator:
    """Produces synthetic gaze points at a fixed sample rate."""

    def __init__(self, sample_hz=30, profile=None, seed=None):
        self.sample_interval = 1.0 / sample_hz
        self.random = random.Random(seed)
        self.forced_profile = profile

        self.started = time.time()
        self.line = 0
        self.x = COLUMN_LEFT
        self.fixation_ends = 0.0
        self.target = (COLUMN_LEFT, FIRST_LINE_Y)
        self.drift_x = 0.0
        self.drift_y = 0.0

    def current_profile(self, now=None):
        """Which reading profile is active right now."""
        if self.forced_profile:
            return self.forced_profile

        now = now if now is not None else time.time()
        total = sum(seconds for _, seconds in SCHEDULE)
        elapsed = (now - self.started) % total

        for name, seconds in SCHEDULE:
            if elapsed < seconds:
                return name
            elapsed -= seconds
        return SCHEDULE[-1][0]

    def _advance(self, now):
        """Choose the next fixation target."""
        settings = PROFILES[self.current_profile(now)]

        low, high = settings["fixation_ms"]
        duration_ms = self.random.uniform(low, high)
        self.fixation_ends = now + duration_ms / 1000

        roll = self.random.random()
        step_low, step_high = settings["saccade_px"]

        if roll < settings["line_reread_chance"] and self.line > 0:
            # Lost the line and hunted back up for it, sometimes by more
            # than one line.
            self.line -= self.random.choice([1, 2, 2, 3])
            self.line = max(0, self.line)
            self.x = COLUMN_LEFT + self.random.uniform(0, 250)
        elif roll < settings["line_reread_chance"] + settings["regression_chance"]:
            # Backtrack within the current line to re-read a word or two.
            self.x = max(COLUMN_LEFT, self.x - self.random.uniform(130, 300))
        else:
            self.x += self.random.uniform(step_low, step_high)

        if self.x > COLUMN_RIGHT:
            # Return sweep to the start of the next line.
            self.line += 1
            self.x = COLUMN_LEFT + self.random.uniform(0, 40)

        if self.line >= LINES_PER_SCREEN:
            # Reader scrolls and starts again at the top.
            self.line = 0

        self.target = (self.x, FIRST_LINE_Y + self.line * LINE_SPACING)

    def sample(self, now=None):
        """Return the next (x, y, blinking) sample.

        With no argument this paces itself in real time, which is what the
        server wants. Passing `now` drives it from a synthetic clock so
        tests can run a simulated minute instantly.
        """
        if now is None:
            time.sleep(self.sample_interval)
            now = time.time()

        if now >= self.fixation_ends:
            self._advance(now)

        # Bounded random walk: the estimate wanders slowly rather than
        # jumping independently each frame.
        self.drift_x += self.random.gauss(0, DRIFT_STEP)
        self.drift_y += self.random.gauss(0, DRIFT_STEP)
        self.drift_x = max(-DRIFT_LIMIT_X, min(DRIFT_LIMIT_X, self.drift_x))
        self.drift_y = max(-DRIFT_LIMIT_Y, min(DRIFT_LIMIT_Y, self.drift_y))

        tx, ty = self.target
        x = tx + self.drift_x + self.random.gauss(0, JITTER_X)
        y = ty + self.drift_y + self.random.gauss(0, JITTER_Y)

        # A blink roughly every four seconds, lasting a few frames.
        blinking = (now * 1000) % 4000 < 120

        return x, y, blinking


def describe_schedule():
    """Human-readable summary of the simulated reading session."""
    parts = []
    elapsed = 0
    for name, seconds in SCHEDULE:
        parts.append(f"{elapsed:>3}s-{elapsed + seconds:<3}s  {name}")
        elapsed += seconds
    parts.append(f"then repeats every {elapsed}s")
    return "\n".join("    " + line for line in parts)


if __name__ == "__main__":
    # Quick self-check: print metrics for each profile in isolation.
    from gaze_metrics import ReadingMetrics

    for profile in ("fluent", "laboured"):
        sim = GazeSimulator(profile=profile, seed=7)
        metrics = ReadingMetrics()

        # Feed 25 simulated seconds from a synthetic clock, so the whole
        # run completes instantly rather than taking 25 real seconds.
        clock = time.time()
        for _ in range(25 * 30):
            clock += 1 / 30
            x, y, blinking = sim.sample(now=clock)
            if not blinking:
                metrics.add_point(x, y, now=clock)

        result = metrics.compute()
        print(f"{profile:>9}: fixation {result['mean_fixation_ms']:>4} ms   "
              f"regressions {result['regression_rate']:.2f}   "
              f"progress {result['progress_px_s']:>6.1f} px/s")
