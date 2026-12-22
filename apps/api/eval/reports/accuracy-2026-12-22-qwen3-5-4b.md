# Resume reading accuracy, 2026-12-22

Model: `qwen3.5:4b`. 11 made-up resumes from eval/resumes.json, one run each. The answer key lists facts the reading must contain, so this measures what was missed. It doesn't count extra skills the model may have invented.

Overall: 96%, the average of every check on every resume.

| Check | Score | Resumes |
|---|---|---|
| skills | 94% | 11 |
| titles | 100% | 11 |
| employers | 100% | 11 |
| institutions | 90% | 10 |
| certifications | 80% | 5 |
| languages | 100% | 4 |
| projects | 100% | 3 |
| seniority | 100% | 11 |
| flags | 100% | 2 |
| no_forbidden_text | 100% | 6 |

## Misses

- teaching-en: skills 67%
- law-en: certifications 0%
- logistics-ru: skills 80%
- logistics-ru: institutions 0%
- data-ru: skills 86%
