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
| Instagram data export (JSON) | Personal | Likes, comments, messages, stories (timestamps) |
| Google Takeout (My Activity / Chrome) | Personal | Visits to online shopping sites (timestamps) |
| Exam calendar | Personal (manual) | Exam dates, course, type |

> **Privacy:** Raw personal data is never uploaded to this repository. Only aggregated, anonymized daily summaries are shared.

## Methods

_To be completed:_ daily aggregation, group comparisons (exam vs. normal days), event study around exams, lagged correlations, regression and mediation analysis.

## Results

_To be completed._

## Repository Structure

```
├── data/
│   ├── raw/            # raw exports (git-ignored, never committed)
│   ├── processed/      # anonymized daily summary tables
│   └── exam_calendar.csv
├── notebooks/          # analysis notebooks
├── src/                # data processing scripts
├── figures/            # charts used in the README / presentation
└── requirements.txt
```

## Limitations

- Correlation does not imply causation.
- Shopping done through mobile apps may not appear in browser history.
