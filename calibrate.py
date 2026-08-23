"""Nine-point gaze calibration.

Shows targets at known screen positions, records the reader's gaze ratios
at each, and fits a mapping from ratio space to pixel space. The result
is saved to calibration.json.

Calibration is personal: it encodes this reader's eye geometry, seating
distance and camera angle. Anyone else testing the system must run this
themselves, or the coordinates will be meaningless.
"""

import tkinter as tk

import cv2
import numpy as np

import screen_mapper
from gaze_tracker import GazeTracker

SAMPLES_PER_POINT = 30
GRID = [0.08, 0.5, 0.92]
WINDOW = "Calibration"


def screen_size():
    root = tk.Tk()
    root.withdraw()
    size = (root.winfo_screenwidth(), root.winfo_screenheight())
    root.destroy()
    return size


def blank(width, height):
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    canvas[:] = (24, 24, 24)
    return canvas


def draw_target(canvas, x, y, progress=None):
    cv2.circle(canvas, (x, y), 22, (60, 60, 60), 2)
    cv2.circle(canvas, (x, y), 8, (0, 220, 255), -1)
    if progress is not None:
        radius = int(22 + 18 * (1 - progress))
        cv2.circle(canvas, (x, y), radius, (0, 220, 255), 2)


def main():
    screen_w, screen_h = screen_size()
    targets = [
        (int(fx * screen_w), int(fy * screen_h))
        for fy in GRID
        for fx in GRID
    ]

    tracker = GazeTracker(smoothing=3)
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("Could not open the webcam. Close any other app using it.")
        return

    cv2.namedWindow(WINDOW, cv2.WND_PROP_FULLSCREEN)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    samples = []

    for i, (tx, ty) in enumerate(targets):
        # Wait for the reader to fixate and confirm.
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            tracker.update(cv2.flip(frame, 1))

            canvas = blank(screen_w, screen_h)
            draw_target(canvas, tx, ty)
            cv2.putText(canvas, f"Point {i + 1} of {len(targets)}",
                        (40, 60), cv2.FONT_HERSHEY_SIMPLEX,
                        0.9, (200, 200, 200), 2)
            cv2.putText(canvas,
                        "Look at the dot, then press SPACE   (ESC to cancel)",
                        (40, 100), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, (140, 140, 140), 1)
            cv2.putText(canvas, "Move your eyes, not your head.",
                        (40, 136), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (110, 110, 110), 1)
            cv2.imshow(WINDOW, canvas)

            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                cap.release()
                cv2.destroyAllWindows()
                print("Calibration cancelled. Nothing was saved.")
                return
            if key == 32:
                break

        # Collect while they keep looking.
        collected = []
        while len(collected) < SAMPLES_PER_POINT:
            ok, frame = cap.read()
            if not ok:
                break
            result = tracker.update(cv2.flip(frame, 1))
            if result and not result["blinking"]:
                collected.append((result["h"], result["v"]))

            canvas = blank(screen_w, screen_h)
            draw_target(canvas, tx, ty, len(collected) / SAMPLES_PER_POINT)
            cv2.putText(canvas, "Keep looking...", (40, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 220, 255), 2)
            cv2.imshow(WINDOW, canvas)
            cv2.waitKey(1)

        if not collected:
            print("Lost the face at this point. Improve the lighting "
                  "and start again.")
            cap.release()
            cv2.destroyAllWindows()
            return

        h_avg = sum(h for h, _ in collected) / len(collected)
        v_avg = sum(v for _, v in collected) / len(collected)
        samples.append((h_avg, v_avg, tx, ty))
        print(f"Point {i + 1}: h={h_avg:.3f} v={v_avg:.3f} -> ({tx}, {ty})")

    cap.release()
    cv2.destroyAllWindows()
    tracker.close()

    coeff_x, coeff_y = screen_mapper.fit(samples)
    error = screen_mapper.rms_error(coeff_x, coeff_y, samples)
    screen_mapper.save(coeff_x, coeff_y, screen_w, screen_h)

    print(f"\nSaved {screen_mapper.CALIBRATION_FILE.name}")
    print(f"Screen: {screen_w} x {screen_h}")
    print(f"Mean fit error: {error:.0f} px "
          f"({100 * error / screen_w:.1f}% of screen width)")

    if error > 0.12 * screen_w:
        print("\nThat error is high. Recalibrate with even lighting on your")
        print("face, no window behind you, and your head held still.")
    else:
        print("\nGood enough to proceed. Keep your seating position the same.")


if __name__ == "__main__":
    main()
