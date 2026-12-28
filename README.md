# Exams, Instagram & Shopping: A Personal Triangle

> How do my exam periods, Instagram usage and online shopping behavior affect each other?

## Research Question

```
              EXAM PERIODS
               /        \
          (1) /          \ (3)
             ↓            ↓
     INSTAGRAM  ───(2)──→  ONLINE SHOPPING
```

Do exams affect my shopping **directly**, or **through Instagram**?

## Hypotheses

- **H1 (Exams → Instagram):** My Instagram activity increases during exam periods.
- **H2 (Instagram → Shopping):** On days with high Instagram activity (or the day after), I visit online shopping sites more often.
- **H3 (Exams → Shopping):** My visits to online shopping sites increase around exam periods.
- **H4 (Mediation):** Part of the effect of exams on shopping goes through Instagram usage.

## Data

| Source | Type | Content |
|---|---|---|
| Instagram data export (JSON) | Personal | Likes, story interactions, saves (timestamps) |
| Google Takeout, Chrome history (JSON) | Personal | Page visits from 25 Dec 2025 (timestamps) |
| Safari history export (JSON) | Personal | Pages from autumn 2025, with long gaps (timestamps) |
| Exam list | Personal (manual) | Exam dates |

> **Privacy:** Raw personal data is never uploaded to this repository. Only aggregated, anonymized daily summaries are shared.

## Building the Daily Table

```
pip install -r requirements.txt
python src/build_daily.py            # reads data/raw, writes data/processed/daily.csv
python -m unittest discover tests    # checks the code on made-up data
```

Each row is one day (Europe/Istanbul time) and holds only counts, never links, names or text.

- **Shopping:** the main measure is sessions, the number of separate times a shopping site was opened in Chrome. A break of more than 30 minutes starts a new session, so one long evening counts once. Shops are recognised from a list of 221 sites selling goods. The list shows personal browsing, so it is not in this repository.
- **Instagram:** number of actions (likes, story interactions, saves), not screen time. Direct messages are not used.
- **Exams:** `exam_period` is the 7 days before an exam plus the exam day, `after_exam` is the 3 days after.
- **Controls:** weekday, public holidays, and sale days (11.11, Black Friday week, 12.12).

A day on which a browser has no data is left empty, so a zero means "no shopping" and not "no data". Safari keeps each page only once, at its last visit, so it is used only to tell whether there was any shopping on a day.

## Methods

`python src/analyze.py` reads the daily table and writes `data/processed/results.csv` and the charts in `figures/`.

- **Model:** Poisson regression on daily counts, so each effect reads as a percent change. The controls above and a slow trend are held constant.
- **H1 and H3:** exam-period days compared with ordinary days. The 3 days after an exam are estimated separately.
- **H2:** shopping when Instagram actions double, on the same day and the next day.
- **H4 (mediation):** the exam effect on shopping is estimated without and then with Instagram in the model. The difference is the part that goes together with Instagram.
- **Uncertainty:** 95% intervals from a bootstrap that redraws 2-week blocks of days, because neighbouring days are alike. For H1 and H3, the exam calendar is also shifted along the year to see how often a wrong calendar gives an effect at least as large.
- **Robustness:** the tests are repeated with shopping pages, with any shopping that day, using only days within 3 weeks of an exam, without the busiest shopping month, with other computer use held constant, and with Safari and autumn 2025 added.

## Results

The main analysis covers 362 days (26 Dec 2025 to 22 Dec 2026) with 27 exams in 6 separate exam periods. There was shopping on 95 of these days.

![Estimated effects with 95% intervals](figures/effects.png)

| Hypothesis | Result | 95% interval | Verdict |
|---|---|---|---|
| H1: more Instagram in exam periods | +1% | -27% to +46% | Not clear |
| H2: more shopping with more Instagram | +3% per doubling | -26% to +58% | Not clear |
| H3: more shopping in exam periods | **-55%** | -81% to -9% | Opposite direction, but not robust |
| H4: part of the exam effect goes through Instagram | 0% | -10% to +9% | Not clear |

**None of the four hypotheses was supported.** This does not show that there is no effect, because with 6 exam periods only large effects could be seen.

Shopping was lower in exam periods, not higher, but this is not a firm finding:

- About 1 in 3 shifted exam calendars gives a difference at least this large (shift test p = 0.32).
- Compared only with days within 3 weeks of an exam, the estimate is -34% with an interval from -72% to +63%.
- Without the busiest shopping month it is -44% with an interval from -78% to +29%.

The drop may therefore reflect when in the year I shop more than the exams themselves.

![Instagram and shopping over time](figures/timeline.png)

![Instagram and shopping around exams](figures/around_exams.png)

## Repository Structure

```
├── data/
│   ├── raw/            # raw exports (git-ignored, never committed)
│   └── processed/      # daily summary table and results
├── notebooks/          # analysis notebooks
├── src/                # data processing scripts
├── tests/              # tests on made-up data
├── figures/            # charts used in the README / presentation
└── requirements.txt
```

## Limitations

- Correlation does not imply causation.
- One person, about one year and 6 exam periods: only large effects could be detected.
- Shopping in phone apps does not appear in the browser history.
- Chrome history starts on 25 December 2025. For the 7 exams in autumn 2025 only Safari is available, and Safari has gaps of up to three months.
- Instagram actions are not the same as time spent on Instagram.
- The shop list was made by hand. Completing it moved the H3 estimate from -50% to -55%, and its interval only then excluded zero.
