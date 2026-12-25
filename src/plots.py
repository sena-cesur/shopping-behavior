"""Figures for the README: the triangle, days around exams, and the timeline."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch

INK, MUTED, GRID, AXIS, EXAM_SHADE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#efefef"
INSTAGRAM, SHOPPING = "#257de0", "#f47230"
SERIES = [("ig_total", "Instagram actions", INSTAGRAM), ("shop_visits", "Shopping-site visits", SHOPPING)]
DAYS_BEFORE, DAYS_AFTER = 14, 7
plt.rcParams.update({
    "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": AXIS, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "axes.axisbelow": True, "ytick.left": False,
})


def _save(figure, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    figure.savefig(folder / name, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(figure)


def triangle(results, folder):
    """The project's main figure: each arrow carries its effect and 95% interval."""
    effects = results[results["check"] == "main"].set_index("effect")
    agreement = results.groupby("effect")["verdict"].nunique()      # 1 = same verdict in every check

    def label(name):
        row = effects.loc[name]
        return f"{row['effect_pct']:+.0f}%", f"95% interval {row['low_pct']:+.0f}% to {row['high_pct']:+.0f}%"

    figure, axis = plt.subplots(figsize=(10, 5.6))
    axis.set(xlim=(0, 10), ylim=(0, 5.6))
    axis.axis("off")
    for x, y, text, color in [(5, 5.0, "Exam period", MUTED), (1.6, 1.6, "Instagram", INSTAGRAM),
                              (8.4, 1.6, "Shopping sites", SHOPPING)]:
        axis.add_patch(FancyBboxPatch((x - 1.05, y - 0.32), 2.1, 0.64, boxstyle="round,pad=0.05,rounding_size=0.15",
                                      facecolor="white", edgecolor=color, linewidth=2))
        axis.text(x, y, text, ha="center", va="center", fontsize=13, fontweight="bold")

    arrows = [("H1 exam period -> Instagram", (4.3, 4.55), (2.0, 2.05), (2.75, 3.6), "right"),
              ("H3 exam period -> shopping", (5.7, 4.55), (8.0, 2.05), (7.25, 3.6), "left"),
              ("H2 Instagram -> shopping (same + next day)", (2.8, 1.6), (7.2, 1.6), (5, 2.05), "center")]
    for name, start, end, (x, y), align in arrows:
        clear = effects.loc[name, "verdict"] != "not clear"
        solid = clear and agreement[name] == 1
        axis.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=20, color=INK if clear else AXIS,
                                       linewidth=2, linestyle="-" if solid else (0, (4, 3)), shrinkA=0, shrinkB=0))
        value, interval = label(name)
        axis.text(x, y, value, ha=align, va="bottom", fontsize=20, fontweight="bold")
        axis.text(x, y - 0.02, interval, ha=align, va="top", fontsize=9.5, color=MUTED)
    axis.text(5, 1.4, "when Instagram actions double, same + next day", ha="center", va="top", fontsize=9.5, color=MUTED)

    value, interval = label("H4 through Instagram")
    axis.text(5, 0.72, f"Part of the exam-shopping link that goes with Instagram: {value} ({interval})",
              ha="center", fontsize=10.5)
    axis.text(5, 0.3, "Compared with ordinary days. Solid arrow: clear in every check. Dashed black: clear in the main "
                      "test only. Dashed gray: not clear. Not causation.", ha="center", fontsize=8.5, color=MUTED)
    axis.set_title("Exams, Instagram and shopping-site visits", loc="left", fontsize=14, fontweight="bold")
    _save(figure, folder, "triangle.png")


def _exam_offset(daily):
    """Signed days from the nearest exam; negative is before. Each day is used once."""
    until, since = daily["days_to_next_exam"].fillna(np.inf), daily["days_since_last_exam"].fillna(np.inf)
    before = (daily["exam_period"] == 1) | (until <= since)
    return (-until).where(before, since)


def around_exams(daily, folder):
    offset = _exam_offset(daily)
    ordinary = (daily["exam_period"] == 0) & (daily["post_exam"] == 0)
    figure, axes = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True)
    for axis, (column, title, color) in zip(axes, SERIES):
        groups = daily[column].astype(float).groupby(offset)
        stats = groups.agg(["mean", "sem"]).reindex(range(-DAYS_BEFORE, DAYS_AFTER + 1))
        axis.axvspan(-7.5, 0.5, color=EXAM_SHADE, linewidth=0)
        axis.axhline(daily.loc[ordinary, column].mean(), color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        axis.vlines(stats.index, (stats["mean"] - 1.96 * stats["sem"]).clip(lower=0),
                    stats["mean"] + 1.96 * stats["sem"], color=color, alpha=0.35, linewidth=2)
        axis.plot(stats.index, stats["mean"], color=color, linewidth=2, marker="o", markersize=6,
                  markeredgecolor="white")
        axis.set_title(f"{title} per day", loc="left", fontsize=11)
        axis.set_ylim(bottom=0)
    axes[-1].set_xticks(range(-DAYS_BEFORE, DAYS_AFTER + 1, 7), ["14 days before", "7 before", "Exam day", "7 after"])
    figure.suptitle("Activity around exams", x=0.125, y=0.98, ha="left", fontsize=14, fontweight="bold")
    figure.text(0.125, 0.02, "Dots: average day. Bars: rough 95% range. Shaded: exam period. "
                             "Dashed: average ordinary day.", fontsize=9, color=MUTED)
    _save(figure, folder, "around_exams.png")


def timeline(daily, folder):
    """Weekly averages, so partial first and last weeks do not look like drops."""
    weekly = daily[[column for column, _, _ in SERIES]].astype(float).resample("W").mean()
    weekly.index -= np.timedelta64(3, "D")      # weeks end on Sunday; draw each at its middle
    figure, axes = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True)
    exam_day = np.timedelta64(1, "D")
    for axis, (column, title, color) in zip(axes, SERIES):
        for day in daily.index[daily["exam_period"] == 1]:
            axis.axvspan(day, day + exam_day, color=EXAM_SHADE, linewidth=0)
        axis.plot(weekly.index, weekly[column], color=color, linewidth=2)
        axis.set_title(f"{title} per day, weekly average", loc="left", fontsize=11)
        axis.set_ylim(bottom=0)
    axes[0].legend(handles=[Patch(color=EXAM_SHADE, label="Exam period")], loc="lower right",
                   bbox_to_anchor=(1, 1), frameon=False, fontsize=9)
    figure.suptitle("Instagram and shopping over time", x=0.125, y=0.99, ha="left", fontsize=14, fontweight="bold")
    _save(figure, folder, "timeline.png")


def draw_all(daily, results, folder):
    triangle(results, folder)
    around_exams(daily, folder)
    timeline(daily, folder)
