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
| Instagram data export (JSON) | Personal | Likes, comments, stories, saves (timestamps) |
| Google Takeout (My Activity / Chrome) | Personal | Visits to online shopping sites (timestamps) |
| Exam calendar | Personal (manual) | Exam dates, course, type |

> **Privacy:** Raw personal data is never uploaded to this repository. Only aggregated, anonymized daily summaries are shared.

## Building the Daily Table

```
pip install -r requirements.txt
python src/build_daily.py            # reads data/raw, writes data/processed/daily.csv
python -m unittest discover tests    # checks the code on made-up data
```

Each row is one day (Europe/Istanbul time) and holds only counts, never links, names or text.

- **Shopping:** Google searches naming a shopping site, visits, sessions, and estimated minutes. Time on a page is the gap until the next visit; a gap over 30 minutes ends the session. The site list is in `src/shopping_sites.py`.
- **Instagram:** number of actions (likes, comments, story interactions, posts, saves), not screen time. Direct messages are not used.
- **Exams:** `exam_period` is the 7 days before an exam plus the exam day, `post_exam` is the 3 days after.
- **Controls:** weekday, month, public holidays, and campaign days (11.11, Black Friday, 12.12).

Only days covered by all three sources are kept, so a zero means "no activity" and not "no data".

## Methods

`python src/analyze.py` reads the daily table and writes `data/processed/results.csv` and the charts in `figures/`.

- **Model:** Poisson regression on daily counts, so each effect reads as a percent change. Weekday, holidays, campaign days and a slow trend are controlled for.
- **H1 and H3:** exam-period days compared with ordinary days. The 3 days after an exam are estimated separately.
- **H2:** shopping when Instagram actions double, on the same day and the next day.
- **H4 (mediation):** the exam effect on shopping is estimated without and then with Instagram in the model. The drop is the part that goes together with Instagram.
- **Uncertainty:** 95% intervals from a bootstrap that redraws 2-week blocks of days, because neighbouring days are alike.
- **Robustness:** the same tests are repeated with shopping sessions, estimated minutes and searches, without September, using only days within 3 weeks of an exam, and with overall computer use held constant.

## Results

366 days (25 Dec 2025 to 25 Dec 2026), 30 exams in 7 separate exam periods, 77 days with a shopping-site visit.

![Triangle with the size of each link](figures/triangle.png)

| Hypothesis | Result | 95% interval | Verdict |
|---|---|---|---|
| H1: more Instagram in exam periods | +47% | -12% to +116% | Not clear |
| H2: more shopping visits with more Instagram | -24% per doubling | -44% to +33% | Not clear |
| H3: more shopping visits in exam periods | **-77%** | -93% to -27% | Opposite direction, but not robust |
| H4: part of the exam effect goes with Instagram | -9% | -31% to +9% | Not clear |

**None of the four hypotheses was supported.** Shopping visits were lower in exam periods, not higher, but this depends on what they are compared with: without September, which holds about 45% of all visits, the link is no longer clear (-65%, interval -90% to +16%). Compared only with days within 3 weeks of an exam, the estimate is close to zero (-2%), with a very wide interval. The drop may therefore reflect term time versus holidays more than exams.

![Instagram and shopping over time](figures/timeline.png)

## Repository Structure

```
├── data/
│   ├── raw/            # raw exports (git-ignored, never committed)
│   ├── processed/      # anonymized daily summary tables
│   └── exam_calendar.csv
├── notebooks/          # analysis notebooks
├── src/                # data processing scripts
├── tests/              # tests on made-up data
├── figures/            # charts used in the README / presentation
└── requirements.txt
```

## Limitations

- Correlation does not imply causation.
- One person, one year and 7 exam periods: only large effects could be detected.
- The browser history comes from one computer. Shopping on the phone is missing.
- Shopping done through mobile apps, or in a browser other than Chrome, does not appear in the history.
- Estimated shopping time is a lower bound: the last page before a break counts as 0 minutes.
