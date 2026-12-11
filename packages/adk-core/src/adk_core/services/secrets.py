"""Resolve Secret References without placing secret values in workspace configuration."""

from __future__ import annotations

import os
from typing import Protocol


class SecretNotFoundError(ValueError):
    """A configured Secret Reference did not resolve to a value."""

    def __init__(self, reference: str) -> None:
        super().__init__(f"Secret Reference {reference!r} was not found or is empty.")


class SecretProvider(Protocol):
    """Resolve a Secret Reference, or raise SecretNotFoundError."""

    def resolve(self, reference: str) -> str: ...


class EnvSecretProvider:
    """Read the environment variable named by the Secret Reference."""

    def resolve(self, reference: str) -> str:
        value = os.environ.get(reference)
        if not value or not value.strip():
            raise SecretNotFoundError(reference)
        return value
