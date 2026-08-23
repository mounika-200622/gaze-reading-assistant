# Gaze-Adaptive Reading Assistant

A reading surface that watches your eyes through an ordinary laptop
webcam, detects when reading is becoming difficult, and reformats the
text in real time — larger type, looser spacing, shorter chunks, softer
contrast — without the reader asking for anything.

No infrared eye tracker. No special hardware. One webcam.

---

## What it does

| Stage | What happens |
|---|---|
| Capture | Webcam frames at ~30 fps |
| Landmarks | MediaPipe Face Mesh, 478 points including both irises |
| Ratios | Iris position **within** each eye, so the signal survives the reader moving closer or further away |
| Calibration | Nine-point fit mapping ratios to screen pixels |
| Metrics | Fixation duration, regression rate and reading progress over a rolling 14-second window |
| Scoring | Compared against the reader's **own** captured baseline |
| Adaptation | Four presentation levels, escalated and relaxed with hysteresis |

---

## Quick start

### 1. Environment

Python **3.12** is required. MediaPipe does not publish wheels for 3.13
or newer, and MediaPipe 1.0.x removed the API this project uses.

```powershell
py -3.12 -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS or Linux, activate with `source venv/bin/activate`.

### 2. Try it without a webcam

The fastest way to see the whole system working:

```powershell
python gaze_server.py --simulate
```

Then open `reading_ui/index.html` in Chrome and press **F11**
(**Fn+F11** on most laptops).

A simulated reader alternates between fluent and laboured reading on a
30 / 50 / 30 second cycle. Watch the struggle gauge climb and the text
reformat itself. No camera, no calibration.

### 3. Run it for real

```powershell
python calibrate.py          # nine-point calibration, once per person
python gaze_server.py        # then open the page and press F11
```

In the browser, press **B** and read normally for 30 seconds. That
captures your personal baseline. Adaptation begins automatically
afterwards.

---

## Keyboard reference

| Key | Action |
|---|---|
| `B` | Capture a 30-second reading baseline |
| `C` | Label the current condition (recorded in the log) |
| `A` | Toggle automatic adaptation |
| `R` | Reset to level 0, keeping the baseline |
| `0`–`3` | Force a presentation level manually |
| `M` | Hide or show the metrics panel |

`0`–`3` is also demo insurance: if tracking misbehaves in front of an
evaluator, one keypress still shows the reformatting.

---

## Running an evaluation

The system logs a CSV row per second to `logs/`. To produce a comparison:

1. Start the server, open the page, press **B** and capture a baseline.
2. Press **C**, label the condition (for example `easy text`), read for
   a minute or two.
3. Press **C** again, label the second condition (for example
   `dense text`), read for the same length of time.
4. Stop the server with `Ctrl+C` and run:

```powershell
python analyse_session.py
```

This prints per-condition means, runs Welch's t-test on the struggle
scores, and writes `logs/comparison.png`.

**Inducing difficulty without a dyslexic participant.** Read dense
unfamiliar academic prose, text in a half-known language, or text set in
a deliberately hostile format. The comparison between conditions is the
result — not the absolute score.

---

## Files

```
gaze_tracker.py        MediaPipe landmarks -> scale-invariant gaze ratios
screen_mapper.py       Ratio -> pixel mapping, fitted and persisted
gaze_metrics.py        Fixations, regressions, reading progress
simulator.py           Synthetic reader, for running without a camera
session_logger.py      CSV logging
gaze_server.py         WebSocket server; webcam or simulation
calibrate.py           Nine-point calibration
analyse_session.py     Summary statistics and comparison chart
reading_ui/index.html  Reading surface, scoring and adaptation
tools/                 Diagnostics, in the order you would use them
docs/                  Report outline
```

Run `python tools/integration_test.py` to verify the whole pipeline.
It takes about 95 seconds and needs no camera.

---

## Limitations

Stated plainly, because they shaped the design.

**Accuracy.** A webcam gives roughly ±150 px of vertical error and ±80 px
horizontal. Text lines are typically 40–90 px apart, so the system
**cannot reliably tell which line you are on**, and never tries to. An
earlier version highlighted the line under the reader's gaze and was
consistently seven or eight lines wrong.

**This is why the metrics are statistical.** Over a 14-second window,
symmetric random error largely cancels while genuine long fixations and
genuine regressions do not. Every threshold in `gaze_metrics.py` sits
deliberately above the noise floor; tuned to eye-tracker literature
instead, they fire on jitter and report constant struggle from a reader
who is not struggling at all.

**Vertical is weaker than horizontal.** Looking down moves the eyelid as
well as the iris, so the iris stays roughly centred between the lids.
Reading is mostly horizontal, which is fortunate.

**Calibration is fragile.** It encodes one reader, one seating position,
one lighting setup. Move significantly and it must be redone.

**Two claims, only one of them ours.** Larger type, increased spacing and
shorter line lengths are established accommodations for readers with
dyslexia; that evidence is not this project's contribution. What is new
here is the *trigger* — applying those accommodations automatically from
gaze, so the reader never has to know which settings help or stop to
change them. That trigger is unvalidated. This is a working system, not
a clinical result.
