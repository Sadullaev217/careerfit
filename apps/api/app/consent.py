"""The agreement people accept before CareerFit reads a resume: the privacy policy, the terms, and AI
processing by the provider this server uses.

The version names the policy date and the AI provider, so switching to a hosted model asks everyone again.
Uploading, analysing and tailoring need the current version; reading, exporting and deleting never do,
so people can always see, take or remove their data.
"""

from typing import Any, Literal, Protocol

from fastapi import HTTPException, status

from app.config import settings

# Change when the privacy policy or terms change in a way people must agree to again.
POLICY_DATE = "2026-12-22"

AiProcessing = Literal["self_hosted", "openrouter", "groq"]

# Who reads the resume for each LLM_PROVIDER. A provider missing here is refused, so the agreement can
# never say "our own server" about a company it doesn't know.
_PROCESSING: dict[str, AiProcessing] = {
    "ollama": "self_hosted",
    "demo": "self_hosted",  # fixed answers without any AI, for tests
    "openrouter": "openrouter",
    "groq": "groq",
}

# Phone apps up to 1.0.1 have wording for these only, and call anything else CareerFit's own server.
SHOWN_BY_OLDER_APPS: frozenset[AiProcessing] = frozenset({"self_hosted", "openrouter"})


class ConsentStore(Protocol):
    def get_consent(self, user_id: str, version: str) -> dict[str, Any] | None: ...


def ai_processing() -> AiProcessing:
    processing = _PROCESSING.get(settings.llm_provider)
    if processing is None:
        raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")
    return processing


def current_version() -> str:
    return f"{POLICY_DATE}.{ai_processing()}"


def current(store: ConsentStore, user_id: str) -> dict[str, Any] | None:
    """The person's acceptance of the current version, unless they withdrew it."""
    row = store.get_consent(user_id, current_version())
    return row if row and not row.get("withdrawn_at") else None


def require(store: ConsentStore, user_id: str) -> None:
    if current(store, user_id) is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={
                "code": "consent_required",
                "message": "Please review and accept the privacy policy and terms first.",
            },
        )
