"""Maps gaze ratios to screen coordinates using a fitted polynomial.

Gaze ratios typically span only about 0.40-0.60 across a whole screen.
Over such a narrow range a full quadratic becomes ill-conditioned - the
squared columns are nearly collinear with the linear ones - so the fit
uses bilinear features instead. The cross term hv matters because
horizontal accuracy degrades when the reader looks up or down.
"""

import json
from pathlib import Path

import numpy as np

CALIBRATION_FILE = Path(__file__).with_name("calibration.json")


def features(h, v):
    """Bilinear feature vector for one gaze sample."""
    return [1.0, h, v, h * v]


def fit(samples):
    """samples: list of (h, v, screen_x, screen_y). Returns (coeff_x, coeff_y)."""
    A = np.array([features(h, v) for h, v, _, _ in samples], dtype=float)
    x_targets = np.array([sx for _, _, sx, _ in samples], dtype=float)
    y_targets = np.array([sy for _, _, _, sy in samples], dtype=float)

    coeff_x, *_ = np.linalg.lstsq(A, x_targets, rcond=None)
    coeff_y, *_ = np.linalg.lstsq(A, y_targets, rcond=None)
    return coeff_x, coeff_y


def predict(coeff_x, coeff_y, h, v):
    f = np.array(features(h, v), dtype=float)
    return float(f @ coeff_x), float(f @ coeff_y)


def rms_error(coeff_x, coeff_y, samples):
    """Mean prediction error in pixels across the calibration points."""
    errors = []
    for h, v, sx, sy in samples:
        px, py = predict(coeff_x, coeff_y, h, v)
        errors.append(((px - sx) ** 2 + (py - sy) ** 2) ** 0.5)
    return sum(errors) / len(errors)


def save(coeff_x, coeff_y, screen_w, screen_h, path=CALIBRATION_FILE):
    Path(path).write_text(json.dumps({
        "coeff_x": list(coeff_x),
        "coeff_y": list(coeff_y),
        "screen_width": screen_w,
        "screen_height": screen_h,
    }, indent=2))


def load(path=CALIBRATION_FILE):
    data = json.loads(Path(path).read_text())
    return (
        np.array(data["coeff_x"]),
        np.array(data["coeff_y"]),
        data["screen_width"],
        data["screen_height"],
    )
