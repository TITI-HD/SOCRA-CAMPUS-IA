from __future__ import annotations

from typing import Any, Protocol


class AIProvider(Protocol):
    """Contrat commun des moteurs de génération et de vectorisation."""

    name: str

    def chat(self, messages: list[dict], json_mode: bool = False, temperature: float = 0.25) -> str: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def health(self) -> bool: ...

    def inspect(self) -> dict[str, Any]: ...

    def benchmark_chat(self, prompt: str) -> dict[str, Any]: ...
