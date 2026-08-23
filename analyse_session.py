"""Turns session logs into the evaluation figures for the report.

    python analyse_session.py                  all logs in logs/
    python analyse_session.py logs/a.csv logs/b.csv

Prints a per-condition summary and writes a comparison chart to
logs/comparison.png. With two or more labelled conditions it also runs
Welch's t-test on the struggle scores, so the report can state whether
the separation is statistically meaningful rather than just visible.
"""

import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LOG_DIR = Path(__file__).with_name("logs")
OUTPUT = LOG_DIR / "comparison.png"

NUMERIC = ["struggle", "mean_fixation_ms", "regression_rate",
           "progress_px_s", "long_ratio"]

LABELS = {
    "struggle": "Struggle score",
    "mean_fixation_ms": "Mean fixation (ms)",
    "regression_rate": "Regression rate",
    "progress_px_s": "Reading progress (px/s)",
}


def read_rows(paths):
    rows = []
    for path in paths:
        with Path(path).open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                parsed = {"condition": row.get("condition") or "unlabelled",
                          "elapsed_s": float(row.get("elapsed_s") or 0),
                          "level": int(row.get("level") or 0),
                          "source": Path(path).name}
                for field in NUMERIC:
                    value = row.get(field, "")
                    parsed[field] = float(value) if value not in ("", None) else None
                rows.append(parsed)
    return rows


def mean(values):
    return sum(values) / len(values) if values else float("nan")


def stdev(values):
    if len(values) < 2:
        return float("nan")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def welch_t(a, b):
    """Welch's t statistic and approximate degrees of freedom."""
    if len(a) < 2 or len(b) < 2:
        return None, None

    va, vb = stdev(a) ** 2, stdev(b) ** 2
    na, nb = len(a), len(b)
    denominator = math.sqrt(va / na + vb / nb)
    if denominator < 1e-12:
        return None, None

    t = (mean(a) - mean(b)) / denominator
    df_num = (va / na + vb / nb) ** 2
    df_den = (va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)
    df = df_num / df_den if df_den > 0 else None
    return t, df


def summarise(rows):
    by_condition = defaultdict(list)
    for row in rows:
        by_condition[row["condition"]].append(row)

    print(f"\n{len(rows)} rows across {len(by_condition)} condition(s)\n")
    header = f"{'condition':<22}{'n':>5}{'struggle':>12}{'fixation ms':>14}" \
             f"{'regress':>10}{'progress':>11}"
    print(header)
    print("-" * len(header))

    for condition, group in sorted(by_condition.items()):
        def column(field):
            return [r[field] for r in group if r[field] is not None]

        struggle = column("struggle")
        struggle_cell = f"{mean(struggle):.3f}" if struggle else "-"
        print(f"{condition:<22}{len(group):>5}{struggle_cell:>12}"
              f"{mean(column('mean_fixation_ms')):>14.0f}"
              f"{mean(column('regression_rate')):>10.2f}"
              f"{mean(column('progress_px_s')):>11.1f}")

    conditions = sorted(by_condition)
    if len(conditions) >= 2:
        a_name, b_name = conditions[0], conditions[1]
        a = [r["struggle"] for r in by_condition[a_name] if r["struggle"] is not None]
        b = [r["struggle"] for r in by_condition[b_name] if r["struggle"] is not None]
        t, df = welch_t(a, b)
        if t is not None:
            print(f"\nWelch's t-test on struggle score")
            print(f"  {a_name} vs {b_name}")
            print(f"  mean {mean(a):.3f} (SD {stdev(a):.3f}) "
                  f"vs {mean(b):.3f} (SD {stdev(b):.3f})")
            print(f"  t = {t:.2f}, df = {df:.1f}")
            print("  |t| above about 2 with this many samples indicates the")
            print("  two conditions separate reliably.")

    return by_condition


def plot(by_condition):
    LOG_DIR.mkdir(exist_ok=True)
    figure, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    figure.suptitle("Reading behaviour by condition", fontsize=13)

    fields = ["struggle", "mean_fixation_ms", "regression_rate", "progress_px_s"]
    conditions = sorted(by_condition)

    for axis, field in zip(axes.flat, fields):
        data = []
        names = []
        for condition in conditions:
            values = [r[field] for r in by_condition[condition]
                      if r[field] is not None]
            if values:
                data.append(values)
                names.append(condition)

        if not data:
            axis.set_visible(False)
            continue

        # Matplotlib renamed this argument in 3.9; support both.
        try:
            axis.boxplot(data, tick_labels=names, widths=0.5)
        except TypeError:
            axis.boxplot(data, labels=names, widths=0.5)
        axis.set_title(LABELS.get(field, field), fontsize=11)
        axis.grid(axis="y", alpha=0.25)
        axis.tick_params(axis="x", labelrotation=15)

    figure.tight_layout(rect=(0, 0, 1, 0.96))
    figure.savefig(OUTPUT, dpi=150)
    print(f"\nChart written to {OUTPUT}")


def main():
    paths = sys.argv[1:]
    if not paths:
        paths = sorted(p for p in LOG_DIR.glob("*.csv")
                       if p.name != "comparison.png")

    if not paths:
        print("No session logs found. Run gaze_server.py to record one.")
        return

    rows = read_rows(paths)
    if not rows:
        print("Logs are empty. Read for at least 30 seconds before stopping.")
        return

    by_condition = summarise(rows)
    plot(by_condition)


if __name__ == "__main__":
    main()
