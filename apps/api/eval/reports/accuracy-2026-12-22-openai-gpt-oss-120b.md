# Resume reading accuracy, 2026-12-22

Model: `openai/gpt-oss-120b`. 11 made-up resumes from eval/resumes.json, one run each. The answer key lists facts the reading must contain, so this measures what was missed. It doesn't count extra skills the model may have invented.

Overall: 98%, the average of every check on every resume.

| Check | Score | Resumes |
|---|---|---|
| skills | 97% | 11 |
| titles | 100% | 11 |
| employers | 100% | 11 |
| institutions | 100% | 10 |
| certifications | 100% | 5 |
| languages | 100% | 4 |
| projects | 100% | 3 |
| seniority | 91% | 11 |
| flags | 100% | 2 |
| no_forbidden_text | 100% | 6 |

## Misses

- welding-en: skills 83%
- marketing-en: skills 80%
- marketing-en: seniority 0%
