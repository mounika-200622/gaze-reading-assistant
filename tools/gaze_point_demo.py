"""Draws a trail wherever you are looking. Verifies calibration quality.

Run this straight after calibrate.py. If the trail roughly follows your
gaze here, the tracking half of the system is working and any problem in
the browser is a coordinate or threshold issue rather than a tracking one.
"""

import sys
from collections import deque
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import screen_mapper                      # noqa: E402
from gaze_tracker import GazeTracker      # noqa: E402

WINDOW = "Gaze point - press q to quit"
TRAIL_LENGTH = 20


def main():
    try:
        coeff_x, coeff_y, screen_w, screen_h = screen_mapper.load()
    except FileNotFoundError:
        print("No calibration.json found. Run calibrate.py first.")
        return

    tracker = GazeTracker(smoothing=6)
    cap = cv2.VideoCapture(0)
    trail = deque(maxlen=TRAIL_LENGTH)

    cv2.namedWindow(WINDOW, cv2.WND_PROP_FULLSCREEN)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        result = tracker.update(cv2.flip(frame, 1))

        canvas = np.zeros((screen_h, screen_w, 3), dtype=np.uint8)
        canvas[:] = (24, 24, 24)

        if result and not result["blinking"]:
            px, py = screen_mapper.predict(coeff_x, coeff_y,
                                           result["h"], result["v"])
            trail.append((int(np.clip(px, 0, screen_w - 1)),
                          int(np.clip(py, 0, screen_h - 1))))

        for i, (x, y) in enumerate(trail):
            weight = (i + 1) / len(trail)
            cv2.circle(canvas, (x, y), int(4 + 10 * weight),
                       (0, int(180 * weight), int(255 * weight)), -1)

        if result and result["blinking"]:
            cv2.putText(canvas, "blink", (40, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 165, 255), 2)

        cv2.imshow(WINDOW, canvas)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    tracker.close()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
