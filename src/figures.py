"""The three figures: effects with intervals, days around exams, and the year."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

INK, MUTED, GRID, SHADE = "#1a1a19", "#6b6a66", "#e6e5e1", "#efeeea"
INSTAGRAM, SHOPPING = "#2a78d6", "#d95926"
MEASURES = [("ig_actions", "Instagram actions per day", INSTAGRAM),
            ("shop_sessions", "Shopping sessions per day (Chrome)", SHOPPING)]
LABELS = {
    "H1 exam period -> Instagram": "H1  Instagram actions in exam periods",
    "H2 Instagram -> shopping": "H2  Shopping when Instagram doubles",
    "H3 exam period -> shopping": "H3  Shopping in exam periods",
    "H4 through Instagram": "H4  Exam effect that goes through Instagram",
}
plt.rcParams.update({
    "font.size": 11, "text.color": INK, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "axes.axisbelow": True, "ytick.left": False,
    "axes.titlelocation": "left", "axes.titlesize": 11,
})


def _save(figure, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    figure.savefig(folder / name, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(figure)


def effects(results, folder):
    main = results[results["run"] == "main"].set_index("effect").loc[list(LABELS)]
    figure, axis = plt.subplots(figsize=(9, 3.4))
    rows = np.arange(len(main))[::-1]
    axis.axvline(0, color=MUTED, linewidth=1)
    axis.hlines(rows, main["low_pct"], main["high_pct"], color=MUTED, linewidth=2)
    axis.plot(main["effect_pct"], rows, "o", color=INK, markersize=9, markeredgecolor="white", markeredgewidth=2)
    for row, value in zip(rows, main["effect_pct"]):
        label = f"{value:+.0f}%" if round(value) else "0%"
        axis.annotate(label, (value, row), xytext=(0, 9), textcoords="offset points", ha="center")
    axis.set_yticks(rows, list(LABELS.values()), color=INK)
    axis.set_ylim(-0.6, len(main) - 0.3)
    axis.grid(axis="y", visible=False)
    axis.grid(axis="x", color=GRID)
    axis.xaxis.set_major_formatter(lambda value, _: f"{value:+.0f}%" if value else "no change")
    axis.set_title("Estimated change and 95% interval. An interval that crosses the line is not a clear effect.", color=MUTED, x=-0.55)
    _save(figure, folder, "effects.png")


def around_exams(daily, folder):
    daily = daily[daily["has_chrome"] == 1]
    before = daily["days_to_exam"].fillna(np.inf) <= daily["days_since_exam"].fillna(np.inf)
    offset = (-daily["days_to_exam"]).where(before | (daily["exam_period"] == 1), daily["days_since_exam"])
    ordinary = (daily["exam_period"] == 0) & (daily["after_exam"] == 0)
    figure, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    for axis, (column, title, color) in zip(axes, MEASURES):
        average = daily[column].astype(float).groupby(offset).mean().reindex(range(-14, 11))
        axis.axvspan(-7.5, 0.5, color=SHADE, linewidth=0)
        axis.axhline(daily.loc[ordinary, column].mean(), color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        axis.plot(average.index, average, color=color, linewidth=2, marker="o", markersize=8, markeredgecolor="white")
        axis.set_title(title)
        axis.set_ylim(bottom=0)
    axes[1].set_xticks([-14, -7, 0, 3, 10], ["14 days before", "7 before", "exam day", "3 after", "10 after"])
    figure.text(0.125, 0.02, "Average by distance to the nearest exam. Shaded: exam period. Dashed: average ordinary day.",
                color=MUTED, fontsize=9.5)
    _save(figure, folder, "around_exams.png")


def timeline(daily, folder):
    figure, axes = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True)
    for axis, (column, title, color) in zip(axes, MEASURES):
        for day in daily.index[daily["exam_period"] == 1]:
            axis.axvspan(day, day + pd.Timedelta(days=1), color=SHADE, linewidth=0)
        weekly = daily[column].astype(float).resample("W").agg(lambda week: week.mean() if week.notna().sum() >= 4 else np.nan)
        axis.plot(weekly.index - pd.Timedelta(days=3), weekly, color=color, linewidth=2)
        axis.set_title(title)
        axis.set_ylim(bottom=0)
    figure.text(0.125, 0.02, "Weekly average. Shaded: exam periods. Chrome history starts on 25 December 2025.",
                color=MUTED, fontsize=9.5)
    _save(figure, folder, "timeline.png")


def draw_all(daily, results, folder):
    effects(results, folder)
    around_exams(daily, folder)
    timeline(daily, folder)
