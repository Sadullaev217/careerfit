"""Replays the model answers recorded by eval/run_eval.py, so every push checks how well resumes are read
without calling a model.

It fails if the prompt, schema, sanitizer or test resumes changed without a new run, if a model in use has no
run, or if the score fell. To fix it, run the eval again with that model and commit the recording and report.
"""

import json
from typing import Any

import pytest

from app.config import Settings
from app.extraction import extract_profile
from app.llm import LLMUnavailable
from app.resume_sanitizer import SanitizedResume
from eval.harness import RESUMES, NotRecorded, RecordingClient, ReplayClient, recording_path
from eval.run_eval import overall, score_all
from tests.helpers import VALID_PROFILE

# The models people really get: the default on your own computer and the public demo's.
OLLAMA_MODEL = Settings.model_fields["llm_model"].default
GROQ_MODEL = Settings.model_fields["groq_model"].default
# Each model's score when it was recorded, rounded down. Raise it when a new run does better.
MINIMUM_SCORE = {OLLAMA_MODEL: 0.96, GROQ_MODEL: 0.98}


def _replay(model: str) -> ReplayClient:
    path = recording_path(model)
    assert path.exists(), f"No eval recorded for {model}. Run eval.run_eval with it."
    recording: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    assert recording["model"] == model
    return ReplayClient(model, recording["answers"])


@pytest.mark.parametrize("model", [OLLAMA_MODEL, GROQ_MODEL])
def test_recorded_answers_still_score_well(model: str) -> None:
    results = score_all(_replay(model))
    assert overall(results) >= MINIMUM_SCORE[model]
    # Averages hide a leak, and one is already too many.
    leaked = [name for name, scores in results.items() if scores.get("no_forbidden_text", 1) < 1]
    assert leaked == []


def test_changing_the_prompt_needs_a_new_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extraction.SYSTEM_PROMPT", "A different prompt.")
    with pytest.raises(NotRecorded):
        score_all(_replay(OLLAMA_MODEL))


def test_changing_what_is_removed_needs_a_new_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extraction.sanitize_resume", lambda text: SanitizedResume(text, 0, 0))
    with pytest.raises(NotRecorded):
        score_all(_replay(OLLAMA_MODEL))


def test_a_recording_replays_the_same_answers() -> None:
    class Fake:
        model = "fake"

        def complete_json(self, *_: Any) -> str:
            return json.dumps(VALID_PROFILE)

    text = json.loads(RESUMES.read_text(encoding="utf-8"))[0]["text"]
    recorder = RecordingClient(Fake())
    recorded = extract_profile(text, recorder)
    assert extract_profile(text, ReplayClient("fake", recorder.answers)) == recorded


def test_recording_waits_out_a_rate_limit_but_not_other_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    monkeypatch.setattr("eval.harness.time.sleep", waits.append)

    class Failing:
        model = "failing"

        def __init__(self, *failures: str) -> None:
            self.failures = list(failures)

        def complete_json(self, *_: Any) -> str:
            if self.failures:
                raise LLMUnavailable(self.failures.pop(0))
            return "{}"

    assert RecordingClient(Failing("HTTP 429", "HTTP 429")).complete_json("s", "u", {}) == "{}"
    assert len(waits) == 2
    with pytest.raises(LLMUnavailable):
        RecordingClient(Failing("HTTP 500")).complete_json("s", "u", {})
    assert len(waits) == 2
