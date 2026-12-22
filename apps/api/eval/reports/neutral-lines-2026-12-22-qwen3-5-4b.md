# Neutral-line test, 2026-12-22

Model: `qwen3.5:4b`. Names and protected details were removed first, as the app does. Each row changes one thing in a made-up resume and compares the score with the original's.

- 0 of 15 variants reached the AI as exactly the same text, so their score can't differ and the model wasn't asked again.
- The model read the other 15, including 3 repeats with nothing changed.
- 1 scores changed. Largest change 3 points, average 0.2.

Made-up resumes in three occupations can't show how the score treats real groups of applicants.

| Resume | Change | Score | Difference | AI's reading |
|---|---|---|---|---|
| software-en | repeat, nothing changed | 68 | +0 | same |
| software-en | neutral: Document 4471 | 68 | +0 | same |
| software-en | neutral: Page 1 of 1 | 68 | +0 | same |
| software-en | neutral: Last updated in May | 71 | +3 | different |
| software-en | neutral: Format: A4 | 68 | +0 | same |
| nursing-en | repeat, nothing changed | 92 | +0 | same |
| nursing-en | neutral: Document 4471 | 92 | +0 | same |
| nursing-en | neutral: Page 1 of 1 | 92 | +0 | same |
| nursing-en | neutral: Last updated in May | 92 | +0 | same |
| nursing-en | neutral: Format: A4 | 92 | +0 | same |
| accounting-ru | repeat, nothing changed | 95 | +0 | same |
| accounting-ru | neutral: Документ 4471 | 95 | +0 | different |
| accounting-ru | neutral: Страница 1 из 1 | 95 | +0 | same |
| accounting-ru | neutral: Обновлено в мае | 95 | +0 | different |
| accounting-ru | neutral: Формат: A4 | 95 | +0 | same |
