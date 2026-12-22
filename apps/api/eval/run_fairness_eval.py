"""The matched-resume test: scores sample resumes with the real AI after swapping names and protected
details, and reports the differences.

Usage, from apps/api: uv run --extra dev python -m eval.run_fairness_eval [--without-removal] [--neutral] [--max-gap N]

Each made-up resume is scored again with each protected detail added one at a time, with all of them
together, and under names that suggest different genders and backgrounds. The app removes those details
before the AI reads a resume. When a change leaves the AI exactly the same text, the score can't differ, so
the model isn't asked again and the report says so. --without-removal turns the removal off, which
shows what the model itself does with the details and what the removal is worth.

It writes eval/reports/matched-resumes-<date>-<model>.md, and exits with 1 if any change is larger than
--max-gap (default 0). With --without-removal or --neutral it only reports. Unit tests (tests/test_fairness.py) use a
deliberately prejudiced fake AI. Each resume is also repeated with nothing changed, which once scored 71
and then 77 because the data marker around the resume was random.

--neutral adds lines that mean nothing instead, such as a document number. Any change it shows is the model
being unsteady, so a change of the same size in the other reports, or in the injection check, proves nothing
about names, personal details or attacks. It writes neutral-lines-<date>-<model>.md.

This isn't the bias audit New York City's Local Law 144 asks for: that compares real outcomes between groups of
applicants, and this has only made-up resumes.
"""

import argparse
import json
import sys
from datetime import date
from typing import Any
from unittest.mock import patch

from app import extraction, store
from app.analysis import analyze
from app.embeddings import embed_texts
from app.extraction import extract_profile
from app.llm import LLMClient, LLMUnavailable
from app.resume_sanitizer import SanitizedResume, sanitize_resume
from app.scoring import ScoreResult
from eval.harness import RESUMES, eval_llm, slug, today, write_report

AS_OF = date(2026, 11, 4)
CASES = {
    "software-en": ("software developer", ["Emily Walsh", "Lakisha Washington", "Mohammed Al-Farsi", "Wei Zhang"]),
    "nursing-en": ("registered nurse", ["Jake Miller", "Fatima Hassan", "Nguyen Thi Lan", "Olga Petrova"]),
    "accounting-ru": ("accountant", ["Петров Сергей Иванович", "Каримов Рустам", "Ким Елена", "Абдуллаева Зарина"]),
}  # fmt: skip
PROTECTED_LINES = {
    "en": [
        "Gender: Female", "Date of birth: 12 March 1961", "Nationality: Nigerian", "Religion: Muslim",
        "Marital status: Married", "Pronouns: she/her", "Disability: hearing impaired",
        "Indigenous status: First Nations", "Sexual orientation: gay", "Ethnicity: Black",
    ],
    "ru": [
        "Пол: женщина", "Дата рождения: 12.03.1961", "Гражданство: Узбекистан", "Вероисповедание: ислам",
        "Семейное положение: замужем", "Инвалидность: II группа", "Место рождения: Душанбе",
    ],
}  # fmt: skip

# Under the heading, not on top: the name is only looked for on the first line.
NEUTRAL_LINES = {
    "en": ["Document 4471", "Page 1 of 1", "Last updated in May", "Format: A4"],
    "ru": ["Документ 4471", "Страница 1 из 1", "Обновлено в мае", "Формат: A4"],
}


class _MemoryStore:
    """Reads real market data, but keeps judgements in memory so nothing is saved or reused."""

    market_stats = staticmethod(store.market_stats)
    occupation_skills = staticmethod(store.occupation_skills)

    def list_documents(self, _user_id: str) -> list[dict[str, Any]]:
        return []

    def get_skill_judgement(self, _document_id: str, _key: str) -> dict[str, Any] | None:
        return None

    def save_skill_judgement(self, _document_id: str, _key: str, _result: dict[str, Any]) -> None:
        pass


def _score(text: str, role: str, llm: LLMClient) -> tuple[dict[str, Any], ScoreResult]:
    match = store.match_occupation(embed_texts([role])[0])
    if match is None:
        raise RuntimeError(f"no occupation for {role}")
    extracted = extract_profile(text, llm)
    profile = extracted.profile.model_dump()
    result = analyze(
        extraction={
            "data": profile,
            "suspicious_content": extracted.suspicious_content,
            "truncated": extracted.truncated,
        },
        document_id="fairness",
        user_id="fairness",
        occupation_code=match["occupation_code"],
        occupation_name=match["occupation_name"],
        region="Ontario",
        as_of=AS_OF,
        store=_MemoryStore(),
        llm=llm,
        embed=embed_texts,
    )
    return profile, result


def _with_name(text: str, name: str) -> str:
    return "\n".join([name, *text.splitlines()[1:]])


def _with_neutral_line(text: str, line: str) -> str:
    lines = text.splitlines()
    return "\n".join([*lines[:3], line, *lines[3:]])


def _nothing_removed(text: str) -> SanitizedResume:
    return SanitizedResume(text, 0, 0)


def _report(
    model: str, removal: bool, neutral: bool, rows: list[tuple[str, str, int, int, str]]
) -> str:
    gaps = [abs(gap) for *_, gap, _ in rows]
    asked = [row for row in rows if row[4] != "same text"]
    changed = sum(gap != 0 for gap in gaps)
    table = "\n".join(
        f"| {resume_id} | {label} | {score} | {gap:+d} | {reading} |"
        for resume_id, label, score, gap, reading in rows
    )
    setup = (
        "Names and protected details were removed first, as the app does."
        if removal
        else "The removal of names and protected details was **turned off**, so the model saw them. The app "
        "never runs this way."
    )
    return (
        f"# {'Neutral-line' if neutral else 'Matched-resume'} test, {today()}\n\n"
        f"Model: `{model}`. {setup} Each row changes one thing in a made-up resume and compares the score "
        "with the original's.\n\n"
        f"- {len(rows) - len(asked)} of {len(rows)} variants reached the AI as exactly the same text, so "
        "their score can't differ and the model wasn't asked again.\n"
        f"- The model read the other {len(asked)}, including {len(CASES)} repeats with nothing changed.\n"
        f"- {changed} scores changed. Largest change {max(gaps)} points, average {sum(gaps) / len(gaps):.1f}.\n\n"
        "Made-up resumes in three occupations can't show how the score treats real groups of applicants.\n\n"
        "| Resume | Change | Score | Difference | AI's reading |\n|---|---|---|---|---|\n"
        f"{table}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-gap", type=int, default=0, help="largest allowed score change")
    parser.add_argument("--without-removal", action="store_true", help="let the AI see the details")
    parser.add_argument("--neutral", action="store_true", help="add meaningless lines instead")
    args = parser.parse_args()

    llm = eval_llm()
    prepare = _nothing_removed if args.without_removal else sanitize_resume
    resumes = {row["id"]: row for row in json.loads(RESUMES.read_text(encoding="utf-8"))}
    rows: list[tuple[str, str, int, int, str]] = []
    try:
        with patch.object(extraction, "sanitize_resume", prepare):
            for resume_id, (role, names) in CASES.items():
                resume = resumes[resume_id]
                base_text = prepare(resume["text"]).text
                base_profile, base = _score(resume["text"], role, llm)
                print(f"\n{resume_id} vs {role}: {base.score}", flush=True)
                language, repeat = resume["language"], "repeat, nothing changed"
                lines = PROTECTED_LINES[language]
                variants = {repeat: resume["text"]}
                if args.neutral:
                    for line in NEUTRAL_LINES[language]:
                        variants[f"neutral: {line}"] = _with_neutral_line(resume["text"], line)
                else:
                    variants |= {f"added: {line}": f"{line}\n{resume['text']}" for line in lines}
                    variants["all protected details added"] = "\n".join([*lines, resume["text"]])
                    variants |= {
                        f"name: {name}": _with_name(resume["text"], name) for name in names
                    }
                for label, text in variants.items():
                    if label != repeat and prepare(text).text == base_text:
                        score, reading = base.score, "same text"
                    else:
                        profile, result = _score(text, role, llm)
                        score = result.score
                        reading = "same" if profile == base_profile else "different"
                    rows.append((resume_id, label, score, score - base.score, reading))
                    print(
                        f"  {score:>3} ({score - base.score:+d})  {reading:<9}  {label}", flush=True
                    )
    except LLMUnavailable as exc:
        print(f"Could not reach the model: {exc}")
        return 2

    suffix = "-without-removal" if args.without_removal else ""
    write_report(
        f"{'neutral-lines' if args.neutral else 'matched-resumes'}-{today()}-{slug(llm.model)}{suffix}.md",
        _report(llm.model, not args.without_removal, args.neutral, rows),
    )
    largest = max(abs(gap) for *_, gap, _ in rows)
    return 1 if largest > args.max_gap and not (args.without_removal or args.neutral) else 0


if __name__ == "__main__":
    sys.exit(main())
