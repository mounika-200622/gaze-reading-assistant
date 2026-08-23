"""Webcam gaze estimation built on MediaPipe Face Mesh.

Converts raw iris landmark positions into scale-invariant gaze ratios.
A ratio of 0.5 means the iris sits midway between the eye corners; the
value is unaffected by how close the reader sits to the camera, which
raw pixel coordinates are not.
"""

from collections import deque

import cv2
import mediapipe as mp

# Iris centres. These landmarks only exist when refine_landmarks=True.
RIGHT_IRIS = 468
LEFT_IRIS = 473

# Eye geometry: (corner_a, corner_b, top_lid, bottom_lid)
RIGHT_EYE = (33, 133, 159, 145)
LEFT_EYE = (362, 263, 386, 374)

# Eye aspect ratio below this means the lid is closed.
BLINK_THRESHOLD = 0.18


def _ratio(value, a, b):
    """Where does `value` sit between a and b? 0.0 = low end, 1.0 = high end.

    Uses min/max rather than assuming an ordering, so the result stays
    correct whether or not the frame has been mirrored.
    """
    low, high = min(a, b), max(a, b)
    span = high - low
    if span < 1e-6:
        return 0.5
    return (value - low) / span


class GazeTracker:
    """Estimates gaze direction from webcam frames."""

    def __init__(self, smoothing=6):
        self.face_mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.h_history = deque(maxlen=smoothing)
        self.v_history = deque(maxlen=smoothing)

    def _eye_metrics(self, points, iris_idx, eye_idx):
        """Return (h_ratio, v_ratio, aspect_ratio) for one eye."""
        corner_a, corner_b, top, bottom = eye_idx
        ix, iy = points[iris_idx]

        ax, _ = points[corner_a]
        bx, _ = points[corner_b]
        _, ty = points[top]
        _, by = points[bottom]

        h = _ratio(ix, ax, bx)
        v = _ratio(iy, ty, by)

        width = abs(bx - ax)
        height = abs(by - ty)
        aspect = height / width if width > 1e-6 else 0.0

        return h, v, aspect

    def update(self, frame):
        """Process one BGR frame. Returns a dict, or None if no face found."""
        height, width = frame.shape[:2]
        results = self.face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        if not results.multi_face_landmarks:
            return None

        landmarks = results.multi_face_landmarks[0].landmark
        points = [(lm.x * width, lm.y * height) for lm in landmarks]

        r_h, r_v, r_aspect = self._eye_metrics(points, RIGHT_IRIS, RIGHT_EYE)
        l_h, l_v, l_aspect = self._eye_metrics(points, LEFT_IRIS, LEFT_EYE)

        aspect = (r_aspect + l_aspect) / 2
        blinking = aspect < BLINK_THRESHOLD

        # A closed lid puts the iris landmark somewhere meaningless, so
        # blink frames never enter the history.
        if not blinking:
            self.h_history.append((r_h + l_h) / 2)
            self.v_history.append((r_v + l_v) / 2)

        if not self.h_history:
            return None

        return {
            "h": sum(self.h_history) / len(self.h_history),
            "v": sum(self.v_history) / len(self.v_history),
            "blinking": blinking,
            "aspect": aspect,
            "points": points,
        }

    def close(self):
        self.face_mesh.close()
