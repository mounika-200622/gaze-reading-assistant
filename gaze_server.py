"""Streams live gaze coordinates and reading metrics to the browser.

Two sources are available:

  python gaze_server.py              webcam  (needs calibration.json)
  python gaze_server.py --simulate   synthetic gaze, no camera needed

Simulation mode exists so the full pipeline - metrics, scoring, adaptive
reformatting, logging - can be run and demonstrated on any machine, and
so the browser side can be developed without a camera attached.

OpenCV and MediaPipe are imported lazily inside the webcam loop, so
simulation mode runs with only numpy and websockets installed.
"""

import argparse
import asyncio
import json
import threading
import time

import websockets

from gaze_metrics import ReadingMetrics
from session_logger import SessionLogger

HOST, PORT = "localhost", 8765

state = {
    "ok": False,
    "x": 0.0,
    "y": 0.0,
    "blinking": False,
    "screen_w": 1920,
    "screen_h": 1080,
    "metrics": {"ready": False},
    "simulated": False,
    "profile": "",
}

# Reported back by the browser so the log knows what was happening.
browser = {"struggle": None, "level": 0, "condition": "unlabelled"}

lock = threading.Lock()
running = True
logger = None


def webcam_loop():
    """Webcam -> gaze ratios -> screen coordinates -> metrics."""
    import cv2
    import numpy as np

    import screen_mapper
    from gaze_tracker import GazeTracker

    try:
        coeff_x, coeff_y, screen_w, screen_h = screen_mapper.load()
    except FileNotFoundError:
        print("\nNo calibration.json found.")
        print("Run  python calibrate.py  first, or start with --simulate.\n")
        return

    tracker = GazeTracker(smoothing=6)
    metrics = ReadingMetrics()
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("\nCould not open the webcam. Close any other app using it,")
        print("or start with --simulate to run without a camera.\n")
        return

    with lock:
        state["screen_w"] = screen_w
        state["screen_h"] = screen_h

    while running:
        ok, frame = cap.read()
        if not ok:
            continue

        result = tracker.update(cv2.flip(frame, 1))

        with lock:
            if result is None:
                state["ok"] = False
            else:
                px, py = screen_mapper.predict(
                    coeff_x, coeff_y, result["h"], result["v"])
                px = float(np.clip(px, 0, screen_w - 1))
                py = float(np.clip(py, 0, screen_h - 1))

                if not result["blinking"]:
                    metrics.add_point(px, py)

                state["ok"] = True
                state["x"] = px
                state["y"] = py
                state["blinking"] = bool(result["blinking"])
                state["metrics"] = metrics.compute()

            _log_row()

    cap.release()
    tracker.close()


def simulate_loop():
    """Synthetic gaze -> metrics. No camera or calibration required."""
    from simulator import GazeSimulator, describe_schedule

    sim = GazeSimulator(sample_hz=30)
    metrics = ReadingMetrics()

    print("Simulated reader schedule:")
    print(describe_schedule())
    print()

    with lock:
        state["simulated"] = True
        state["screen_w"] = 1920
        state["screen_h"] = 1080

    while running:
        x, y, blinking = sim.sample()

        if not blinking:
            metrics.add_point(x, y)

        with lock:
            state["ok"] = True
            state["x"] = x
            state["y"] = y
            state["blinking"] = blinking
            state["metrics"] = metrics.compute()
            state["profile"] = sim.current_profile()
            _log_row()


def _log_row():
    """Called with `lock` held."""
    if logger is None:
        return
    logger.log(
        state["metrics"],
        browser["struggle"],
        browser["level"],
        browser["condition"],
    )


async def send_loop(websocket):
    while True:
        with lock:
            payload = dict(state)
        await websocket.send(json.dumps(payload))
        await asyncio.sleep(1 / 30)


async def receive_loop(websocket):
    """The browser reports its score, level and condition label back."""
    async for raw in websocket:
        try:
            message = json.loads(raw)
        except (ValueError, TypeError):
            continue

        with lock:
            if "struggle" in message:
                browser["struggle"] = message["struggle"]
            if "level" in message:
                browser["level"] = message["level"]
            if "condition" in message and message["condition"]:
                browser["condition"] = str(message["condition"])[:60]
                print(f"  condition set to: {browser['condition']}")


async def handler(websocket, path=None):
    print("  browser connected")
    try:
        await asyncio.gather(send_loop(websocket), receive_loop(websocket))
    except websockets.ConnectionClosed:
        print("  browser disconnected")


async def main(simulate, log):
    global logger

    if log:
        logger = SessionLogger(prefix="sim" if simulate else "session")
        print(f"Logging to {logger.path}")

    target = simulate_loop if simulate else webcam_loop
    thread = threading.Thread(target=target, daemon=True)
    thread.start()

    mode = "SIMULATION (no camera)" if simulate else "WEBCAM"
    print(f"Mode:   {mode}")
    print(f"Server: ws://{HOST}:{PORT}")
    print("Open reading_ui/index.html, then press F11 for fullscreen.")
    print("Ctrl+C to stop.\n")

    try:
        async with websockets.serve(handler, HOST, PORT):
            await asyncio.Future()
    except OSError:
        print(f"\nPort {PORT} is already in use. Another gaze_server.py is")
        print("probably still running. Stop it, then start this one again.")
        print("On Windows:  taskkill /IM python.exe /F\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true",
                        help="use synthetic gaze instead of a webcam")
    parser.add_argument("--no-log", action="store_true",
                        help="skip writing a CSV session log")
    args = parser.parse_args()

    try:
        asyncio.run(main(args.simulate, not args.no_log))
    except KeyboardInterrupt:
        running = False
        time.sleep(0.2)
        if logger:
            logger.close()
            print(f"\nSession log saved: {logger.path}")
        print("Stopped.")
