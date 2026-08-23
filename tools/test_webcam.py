"""Smallest possible camera check. If this fails, nothing else can work."""

import cv2

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("Could not open the webcam.")
    print("Close any other app using it, or try VideoCapture(1).")
    raise SystemExit(1)

print("Webcam opened. Press q to quit.")

while True:
    ok, frame = cap.read()
    if not ok:
        print("Failed to grab a frame.")
        break

    cv2.imshow("Webcam test - press q to quit", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
