"""Shows only the eye contours and iris centres, with live coordinates.

Move your eyes without moving your head and watch the red iris markers
travel inside the green eye outlines. That movement is the raw signal
the whole project is built on.
"""

import cv2
import mediapipe as mp

RIGHT_IRIS_CENTER = 468
LEFT_IRIS_CENTER = 473
RIGHT_EYE = [33, 160, 158, 133, 153, 144]
LEFT_EYE = [362, 385, 387, 263, 373, 380]

mp_face_mesh = mp.solutions.face_mesh
cap = cv2.VideoCapture(0)


def to_pixels(landmark, width, height):
    return int(landmark.x * width), int(landmark.y * height)


with mp_face_mesh.FaceMesh(
    max_num_faces=1,
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5,
) as face_mesh:

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        results = face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        if results.multi_face_landmarks:
            lm = results.multi_face_landmarks[0].landmark

            for idx in RIGHT_EYE + LEFT_EYE:
                x, y = to_pixels(lm[idx], w, h)
                cv2.circle(frame, (x, y), 2, (0, 255, 0), -1)

            rx, ry = to_pixels(lm[RIGHT_IRIS_CENTER], w, h)
            lx, ly = to_pixels(lm[LEFT_IRIS_CENTER], w, h)
            cv2.circle(frame, (rx, ry), 3, (0, 0, 255), -1)
            cv2.circle(frame, (lx, ly), 3, (0, 0, 255), -1)

            cv2.putText(frame, f"R iris ({rx}, {ry})   L iris ({lx}, {ly})",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (255, 255, 0), 2)

        cv2.imshow("Eye landmarks - press q to quit", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

cap.release()
cv2.destroyAllWindows()
