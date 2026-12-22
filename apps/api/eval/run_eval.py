"""Scores the extractor on eval/resumes.json with the configured model (LLM_PROVIDER).

Usage, from apps/api: uv run --extra dev python -m eval.run_eval [--model OLLAMA_MODEL]

Writes the scores to eval/reports and the model's raw answers to eval/recordings. CI replays those answers
(tests/test_eval_recordings.py), so it checks quality on every push without calling a model.
"""

import argparse
import json
import statistics
import sys
import time

from app.config import settings
from app.extraction import ExtractionFailed, extract_profile
from app.llm import LLMClient, LLMUnavailable, OllamaClient
from eval.harness import (
    RECORDINGS,
    RESUMES,
    RecordingClient,
    eval_llm,
    recording_path,
    today,
    write_report,
)
from eval.scoring import CHECKS, score_profile


def score_all(llm: LLMClient) -> dict[str, dict[str, float]]:
    """Every resume's checks. A resume the model couldn't read gets 0 on each, never a pass."""
    results: dict[str, dict[str, float]] = {}
    for resume in json.loads(RESUMES.read_text(encoding="utf-8")):
        started = time.perf_counter()
        try:
            profile = extract_profile(resume["text"], llm).profile
        except ExtractionFailed as exc:
            print(f"{resume['id']:<28} FAILED {exc.code}")
            results[resume["id"]] = dict.fromkeys(CHECKS, 0.0)
            continue
        scores = score_profile(profile, resume["expected"])
        results[resume["id"]] = scores
        misses = {check: round(value, 2) for check, value in scores.items() if value < 1}
        seconds = time.perf_counter() - started
        print(
            f"{resume['id']:<28} {statistics.mean(scores.values()):4.0%} {seconds:4.0f}s {misses}"
        )
    return results


def by_check(results: dict[str, dict[str, float]]) -> dict[str, float]:
    return {
        check: statistics.mean(scores[check] for scores in results.values() if check in scores)
        for check in CHECKS
        if any(check in scores for scores in results.values())
    }


def overall(results: dict[str, dict[str, float]]) -> float:
    return statistics.mean(value for scores in results.values() for value in scores.values())


def report(model: str, results: dict[str, dict[str, float]]) -> str:
    checks = "\n".join(
        f"| {check} | {value:.0%} | {sum(check in scores for scores in results.values())} |"
        for check, value in by_check(results).items()
    )
    misses = "\n".join(
        f"- {resume_id}: {check} {value:.0%}"
        for resume_id, scores in results.items()
        for check, value in scores.items()
        if value < 1
    )
    return (
        f"# Resume reading accuracy, {today()}\n\n"
        f"Model: `{model}`. {len(results)} made-up resumes from eval/resumes.json, one run each. The answer "
        "key lists facts the reading must contain, so this measures what was missed. It doesn't count "
        "extra skills the model may have invented.\n\n"
        f"Overall: {overall(results):.0%}, the average of every check on every resume.\n\n"
        f"| Check | Score | Resumes |\n|---|---|---|\n{checks}\n\n"
        f"## Misses\n\n{misses or 'None.'}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", help="an Ollama model to try instead of the configured one")
    model = parser.parse_args().model
    llm = RecordingClient(
        OllamaClient(settings.ollama_url, model, settings.llm_timeout_seconds)
        if model
        else eval_llm()
    )
    try:
        results = score_all(llm)
    except LLMUnavailable as exc:
        print(f"Could not reach the model: {exc}")
        return 2

    print(f"\n{llm.model}: {overall(results):.1%} overall")
    for check, value in by_check(results).items():
        print(f"{check:<20} {value:5.0%}")
    RECORDINGS.mkdir(exist_ok=True)
    recording_path(llm.model).write_text(
        json.dumps(
            {"model": llm.model, "date": today(), "answers": llm.answers},
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    path = recording_path(llm.model).stem.removeprefix("extraction-")
    write_report(f"accuracy-{today()}-{path}.md", report(llm.model, results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
