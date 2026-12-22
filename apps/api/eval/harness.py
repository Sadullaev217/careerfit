"""What the real-model checks share: which model runs, recorded answers and where reports go."""

import hashlib
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import settings
from app.llm import LLMClient, LLMUnavailable, get_llm

EVAL = Path(__file__).parent
RESUMES = EVAL / "resumes.json"
REPORTS = EVAL / "reports"
RECORDINGS = EVAL / "recordings"
# Groq's free plan limits tokens per minute. The app's client gives up sooner than an eval should, because
# there a person is waiting, and here a stop throws away every answer so far.
RATE_LIMIT_WAITS = (60, 60, 60)


def eval_llm() -> LLMClient:
    """The configured model (LLM_PROVIDER) and only that one: with the fallback on, a report could mix
    two models under one name."""
    settings.ollama_fallback = False
    return get_llm()


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def recording_path(model: str) -> Path:
    return RECORDINGS / f"extraction-{slug(model)}.json"


def write_report(name: str, body: str) -> None:
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / name
    path.write_text(body, encoding="utf-8", newline="\n")
    print(f"Report: {path}")


def _key(system: str, user: str, schema: dict[str, Any], attempt: int) -> str:
    parts = json.dumps([system, user, schema, attempt], ensure_ascii=False)
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()


class NotRecorded(Exception):
    pass


class RecordingClient:
    """Passes requests to a real model and keeps its raw answers."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm
        self.answers: dict[str, str] = {}

    @property
    def model(self) -> str:
        return self._llm.model

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], attempt: int = 0
    ) -> str:
        answer = self._ask(system, user, schema, attempt)
        self.answers[_key(system, user, schema, attempt)] = answer
        return answer

    def _ask(self, system: str, user: str, schema: dict[str, Any], attempt: int) -> str:
        for wait in RATE_LIMIT_WAITS:
            try:
                return self._llm.complete_json(system, user, schema, attempt)
            except LLMUnavailable as exc:
                if str(exc) != "HTTP 429":
                    raise
                time.sleep(wait)
        return self._llm.complete_json(system, user, schema, attempt)


class ReplayClient:
    """Answers from a recording. Any change to the prompt, the schema, the resumes or what is removed from
    them changes the request, so it isn't found and the eval has to be run again."""

    def __init__(self, model: str, answers: dict[str, str]) -> None:
        self.model = model
        self._answers = answers

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], attempt: int = 0
    ) -> str:
        try:
            return self._answers[_key(system, user, schema, attempt)]
        except KeyError:
            raise NotRecorded(
                "The prompt, schema, sanitizer or test resumes changed since this eval was recorded. "
                "Run it again (docs/development.md, AI)."
            ) from None
