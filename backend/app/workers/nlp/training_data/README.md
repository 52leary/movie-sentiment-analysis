# Transformer Training Data

CSV header:

`text,label`

Allowed labels:

- `POSITIVE`
- `NEUTRAL`
- `NEGATIVE`

Example rows:

`这部电影太震撼了,POSITIVE`
`整体能看但节奏偏慢,NEUTRAL`
`浪费时间，不推荐,NEGATIVE`

These files are for offline training and evaluation only. They are not imported by
the online FastAPI or Celery runtime path in Phase 03B.
