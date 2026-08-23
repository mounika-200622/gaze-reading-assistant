"""Writes one CSV row per second of reading, for offline analysis.

Each row carries the raw metrics, the struggle score the browser
computed, the adaptation level in force, and a condition label. The
condition label is what makes a controlled comparison possible: read the
same passage under two conditions, label each, and analyse_session.py
will produce the comparison.
"""

import csv
import time
from datetime import datetime
from pathlib import Path

LOG_DIR = Path(__file__).with_name("logs")

FIELDS = [
    "timestamp",
    "elapsed_s",
    "condition",
    "level",
    "struggle",
    "mean_fixation_ms",
    "regression_rate",
    "progress_px_s",
    "long_ratio",
    "fixation_count",
]

MIN_INTERVAL = 1.0  # seconds between rows


class SessionLogger:
    """Appends metric rows to a timestamped CSV file."""

    def __init__(self, directory=LOG_DIR, prefix="session"):
        self.directory = Path(directory)
        self.directory.mkdir(exist_ok=True)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = self.directory / f"{prefix}_{stamp}.csv"
        self.started = time.time()
        self._last_write = 0.0

        self._handle = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._handle, fieldnames=FIELDS)
        self._writer.writeheader()
        self._handle.flush()

    def log(self, metrics, struggle, level, condition):
        """Write a row, at most once per MIN_INTERVAL seconds."""
        now = time.time()
        if now - self._last_write < MIN_INTERVAL:
            return False
        if not metrics.get("ready"):
            return False

        self._last_write = now
        self._writer.writerow({
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "elapsed_s": round(now - self.started, 1),
            "condition": condition or "unlabelled",
            "level": level,
            "struggle": round(struggle, 3) if struggle is not None else "",
            "mean_fixation_ms": metrics.get("mean_fixation_ms", ""),
            "regression_rate": metrics.get("regression_rate", ""),
            "progress_px_s": metrics.get("progress_px_s", ""),
            "long_ratio": metrics.get("long_ratio", ""),
            "fixation_count": metrics.get("fixation_count", ""),
        })
        self._handle.flush()
        return True

    def close(self):
        if not self._handle.closed:
            self._handle.close()
