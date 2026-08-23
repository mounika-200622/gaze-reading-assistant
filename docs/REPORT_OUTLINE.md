# Report outline

A structure for the written submission, with the material each section
can draw on. The engineering decisions that came from *failures* are the
strongest content here — a project that documents why its obvious first
design didn't work reads as far more competent than one that presents a
clean story.

---

## 1. Problem statement

Readers with dyslexia and other reading difficulties benefit from
presentation changes — larger type, wider letter and line spacing,
shorter measures, reduced contrast. Those accommodations exist and are
well documented. The gap is that applying them requires the reader to
know which settings help and to stop and change them.

Assistive technology in this space is dominated by text-to-speech, which
replaces reading rather than supporting it.

**Research question.** Can commodity webcam gaze estimation detect
reading difficulty reliably enough to trigger presentation adaptation
automatically?

## 2. Related work

Three strands to cover:

- Eye movements in reading — fixations, saccades, regressions, and what
  each indicates about comprehension load
- Presentation effects for dyslexic readers — the evidence for spacing,
  type size and measure
- Webcam-based gaze estimation — appearance-based methods, and the
  accuracy gap against infrared trackers

## 3. System design

Use the pipeline table from the README. Explain the two-process
architecture and why the reading surface is real HTML: genuine CSS
reflow is the intervention, and reimplementing text layout in OpenCV
would have made the adaptation half impossible.

### 3.1 Scale-invariant gaze ratios

Explain why raw iris pixel coordinates are unusable and the ratio
between eye corners is not. Include the point that numerator and
denominator scale together when the reader moves.

### 3.2 Calibration

Nine points, bilinear least-squares fit. Worth stating why a full
quadratic was rejected: gaze ratios span only about 0.40–0.60, over
which the squared terms become nearly collinear with the linear ones,
producing wild extrapolation outside the calibrated region.

## 4. Struggle detection

The heart of the report.

### 4.1 The line-tracking failure

The first design highlighted the line under the reader's gaze. It was
consistently seven or eight lines wrong. Vertical error is around
±150 px; line spacing was around 42 px. **Include the arithmetic** —
this is the single most convincing paragraph available, because it shows
the limitation was diagnosed rather than discovered by accident.

### 4.2 Redesign around statistics

Over a 14-second window, symmetric random error cancels; genuine long
fixations and genuine regressions do not. Metrics used: mean fixation
duration, long-fixation ratio, regression rate, and reading progress as
a least-squares slope of gaze y against time.

State why the slope replaced a first-versus-last comparison: a single
noisy endpoint dominated the latter, at one point reporting −37 px/s for
a reader progressing normally down the page.

### 4.3 Thresholds set by the noise floor

Three concrete cases worth documenting:

- Same-line tolerance had to exceed vertical noise, or in-line
  backtracks were misread as line changes and never counted
- A maximum fixation duration was required, because a struggling reader
  makes saccades *shorter* than the fixation clustering radius — without
  the cap, fixations merged into one endless cluster and struggle became
  invisible exactly when it mattered most
- Line return sweeps are large leftward jumps and were being counted as
  regressions, which reported a fluent reader as regressing on 59% of
  transitions

### 4.4 Baseline-relative scoring

Absolute thresholds label a naturally slow reader as permanently
struggling. Scoring compares each window against a 30-second baseline
captured from the same reader, using medians for robustness.

## 5. Adaptive presentation

Four levels, each escalating the same properties. Control-loop details
worth explaining:

- **Hysteresis** — a higher bar to escalate than to relax, so text does
  not oscillate
- **Dwell requirements** — 3 s of sustained struggle to escalate, 7 s to
  relax
- **Settle period** — 5 s of metrics discarded after any layout change,
  because the reader is hunting for their place rather than reading, and
  the system must not react to the consequences of its own change
- **EMA smoothing** on the struggle score before thresholding

Note the design synergy: the adaptation makes text larger and more
widely spaced, which is also the format the tracker reads most reliably.

## 6. Evaluation

### 6.1 Method

Within-subject comparison. Each participant reads under an easy and a
difficult condition, with a baseline captured first. Difficulty induced
by text choice or by removing corrective lenses.

State the ethical position plainly: no dyslexic participants were
recruited, and induced difficulty is a proxy, not a substitute.

### 6.2 Results

Use `analyse_session.py` output — per-condition means, Welch's t-test,
and `logs/comparison.png`.

### 6.3 Simulation validation

`tools/integration_test.py` runs the full pipeline against a synthetic
reader with known ground truth. This is genuinely worth reporting: it
verifies that the metrics respond in the correct direction, and it was
the harness that exposed the fixation-merging and return-sweep bugs in
section 4.3.

## 7. Limitations and future work

Take the Limitations section of the README wholesale. Add:

- Per-word adaptation would need an infrared tracker
- A learned struggle classifier instead of a weighted heuristic, given
  labelled data
- Validation with dyslexic readers, which is the obvious next step and
  the one this project cannot claim

## 8. Conclusion

Be precise about the two claims. The accommodations are established
prior work. The contribution is the automatic trigger, demonstrated as a
working system on commodity hardware and shown to separate two reading
conditions — not shown to help dyslexic readers, which would require a
study this project did not run.

---

## Figures worth including

1. Pipeline diagram — the seven stages
2. Eye landmark diagram — indices 33, 133, 159, 145, 468
3. The gaze ratio at 0.2 / 0.5 / 0.8
4. Error circle against line spacing — the line-tracking failure
5. `logs/comparison.png` — the evaluation result
6. Screenshots of level 0 and level 3 side by side
