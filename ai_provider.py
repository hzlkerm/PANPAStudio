from typing import Iterator, Protocol


class AIProviderError(RuntimeError):
    pass


class AIProvider(Protocol):
    display_name: str
    privacy_notice: str
    default_model: str

    def list_models(self) -> list[str]: ...

    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> Iterator[str]: ...

    def complete(self, model: str, prompt: str) -> str: ...


def create_ai_provider(name: str = "ollama") -> AIProvider:
    if name == "ollama":
        from ollama_provider import OllamaProvider

        return OllamaProvider()
    raise ValueError(f"Bilinmeyen AI sağlayıcısı: {name}")
