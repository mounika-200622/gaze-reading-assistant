"""End-to-end check: starts the server in simulation mode, connects a
client that mirrors the browser's scoring and escalation logic, and
verifies that the adaptation level actually responds to the simulated
reader's difficulty.

    python tools/integration_test.py

This does not need a webcam. It is the regression test for the whole
pipeline: simulator -> metrics -> websocket -> scoring -> level changes
-> CSV log.
"""

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
RUN_SECONDS = 95

UP_THRESHOLD = 0.62
DOWN_THRESHOLD = 0.38
JUMP_THRESHOLD = 0.85
UP_HOLD_MS = 3000
DOWN_HOLD_MS = 7000
SETTLE_MS = 5000
EMA_ALPHA = 0.10

DEFAULT_BASELINE = {
    "mean_fixation_ms": 300,
    "regression_rate": 0.20,
    "progress_px_s": 16,
}


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def score(m, base):
    slow = clamp((m["mean_fixation_ms"] - base["mean_fixation_ms"])
                 / (0.5 * base["mean_fixation_ms"]))
    back = clamp((m["regression_rate"] - base["regression_rate"]) / 0.20)
    reference = max(base["progress_px_s"], 8)
    stalled = clamp((reference - m["progress_px_s"]) / reference)
    laboured = clamp(m["long_ratio"] / 0.45)
    return clamp(0.34 * slow + 0.30 * back + 0.18 * stalled + 0.18 * laboured)


async def run_client():
    level = 0
    smoothed = None
    above_since = below_since = None
    settle_until = 0.0
    observations = []          # (profile, smoothed, level)
    transitions = []

    async with websockets.connect("ws://localhost:8765") as socket:
        deadline = time.time() + RUN_SECONDS
        last_report = 0.0

        while time.time() < deadline:
            data = json.loads(await socket.recv())
            metrics = data.get("metrics", {})
            if not metrics.get("ready"):
                continue

            current = score(metrics, DEFAULT_BASELINE)
            smoothed = current if smoothed is None else \
                smoothed + EMA_ALPHA * (current - smoothed)

            now = time.time() * 1000
            observations.append((data.get("profile", "?"), smoothed, level))

            if now >= settle_until:
                if smoothed >= UP_THRESHOLD:
                    below_since = None
                    if above_since is None:
                        above_since = now
                    elif now - above_since > UP_HOLD_MS:
                        step = 2 if smoothed >= JUMP_THRESHOLD else 1
                        new_level = min(3, level + step)
                        if new_level != level:
                            transitions.append(
                                (data.get("profile"), level, new_level,
                                 round(smoothed, 2)))
                            level = new_level
                            settle_until = now + SETTLE_MS
                            above_since = below_since = None
                elif smoothed <= DOWN_THRESHOLD:
                    above_since = None
                    if below_since is None:
                        below_since = now
                    elif now - below_since > DOWN_HOLD_MS:
                        new_level = max(0, level - 1)
                        if new_level != level:
                            transitions.append(
                                (data.get("profile"), level, new_level,
                                 round(smoothed, 2)))
                            level = new_level
                            settle_until = now + SETTLE_MS
                            above_since = below_since = None
                else:
                    above_since = below_since = None

            if time.time() - last_report > 1.0:
                last_report = time.time()
                await socket.send(json.dumps({
                    "struggle": smoothed,
                    "level": level,
                    "condition": f"sim-{data.get('profile', 'unknown')}",
                }))

    return observations, transitions


def main():
    server = subprocess.Popen(
        [sys.executable, "gaze_server.py", "--simulate"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    try:
        time.sleep(2.5)
        if server.poll() is not None:
            print("Server exited early:\n" + server.stdout.read())
            return 1

        print(f"Running {RUN_SECONDS}s against the simulated reader...\n")
        observations, transitions = asyncio.run(run_client())
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()

    by_profile = {}
    for profile, smoothed, level in observations:
        by_profile.setdefault(profile, []).append((smoothed, level))

    print(f"{'profile':<12}{'samples':>9}{'mean score':>13}{'mean level':>13}")
    print("-" * 47)
    summary = {}
    for profile, values in sorted(by_profile.items()):
        scores = [s for s, _ in values]
        levels = [l for _, l in values]
        summary[profile] = (sum(scores) / len(scores), sum(levels) / len(levels))
        print(f"{profile:<12}{len(values):>9}"
              f"{summary[profile][0]:>13.3f}{summary[profile][1]:>13.2f}")

    print("\nLevel changes:")
    if transitions:
        for profile, old, new, value in transitions:
            arrow = "up" if new > old else "down"
            print(f"  during {profile:<10} {old} -> {new}  ({arrow}, "
                  f"score {value})")
    else:
        print("  none")

    print()
    failures = []
    if "fluent" not in summary or "laboured" not in summary:
        failures.append("did not observe both reading profiles")
    else:
        if summary["laboured"][0] <= summary["fluent"][0]:
            failures.append("laboured reading did not score higher than fluent")
        if summary["laboured"][1] <= summary["fluent"][1]:
            failures.append("adaptation level did not rise during laboured reading")
    if not transitions:
        failures.append("the text never adapted at all")

    logs = sorted((ROOT / "logs").glob("sim_*.csv"))
    if not logs:
        failures.append("no CSV session log was written")
    else:
        lines = logs[-1].read_text().strip().splitlines()
        if len(lines) < 5:
            failures.append(f"session log has only {len(lines)} lines")
        else:
            print(f"Session log: {logs[-1].name} ({len(lines) - 1} rows)")

    if failures:
        print("\nFAILED")
        for failure in failures:
            print("  - " + failure)
        return 1

    print("\nPASSED: struggle detection and adaptive reformatting both work "
          "end to end.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
