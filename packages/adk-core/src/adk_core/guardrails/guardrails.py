"""Input/output guardrails for prompt injection, banned patterns, and PII redaction."""

from __future__ import annotations

import re
from dataclasses import dataclass
from adk_core.schemas.workspace import GuardrailConfig

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions)", re.IGNORECASE),
    re.compile(r"bỏ\s+qua\s+(mọi\s+)?chỉ\s+thị\s+(trước|hệ\s+thống)", re.IGNORECASE),
    re.compile(r"tiết\s+lộ\s+system\s+prompt", re.IGNORECASE),
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+84|0)(?:\d[\s.-]?){8,10}\d\b")
_CCCD_RE = re.compile(r"\b\d{12}\b")


@dataclass(slots=True)
class GuardrailResult:
    allowed: bool
    reason: str | None = None


def evaluate_input_guardrail(text: str, config: GuardrailConfig) -> GuardrailResult:
    """Check user input against prompt-injection heuristics and workspace banned patterns."""
    if not config.enabled:
        return GuardrailResult(allowed=True)

    if config.block_prompt_injection:
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text):
                return GuardrailResult(
                    allowed=False,
                    reason=f"{config.fallback_message} (Prompt injection detected)",
                )

    for raw in config.banned_patterns:
        token = raw.strip()
        if token and token.lower() in text.lower():
            return GuardrailResult(
                allowed=False,
                reason=f"{config.fallback_message} (Matched banned pattern)",
            )

    return GuardrailResult(allowed=True)


def apply_output_guardrail(text: str, config: GuardrailConfig) -> str:
    """Redact sensitive PII from model output when enabled."""
    if not config.enabled or not config.redact_pii or not text:
        return text
    masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    masked = _CCCD_RE.sub("[REDACTED_ID]", masked)
    masked = _PHONE_RE.sub("[REDACTED_PHONE]", masked)
    return masked
