"""Offline boundary adapters for ADK and runtime-api integration tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from adk_core.services.secrets import SecretNotFoundError


class FakeSecretProvider:
    def __init__(self, values: Mapping[str, str]) -> None:
        self._values = dict(values)

    def resolve(self, reference: str) -> str:
        value = self._values.get(reference)
        if not value or not value.strip():
            raise SecretNotFoundError(reference)
        return value


class StubLlm(BaseLlm):
    """Reply offline using static text or an async handler returning an ADK response."""

    reply: str = "Offline reply"
    handler: Callable[[LlmRequest, bool], Awaitable[LlmResponse]] | None = Field(
        default=None, exclude=True, repr=False,
    )

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        if self.handler is not None:
            yield await self.handler(llm_request, stream)
        else:
            yield LlmResponse(
                content=types.Content(role="model", parts=[types.Part.from_text(text=self.reply)]),
                turn_complete=True,
            )
