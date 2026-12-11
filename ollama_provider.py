import json
from typing import Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ai_provider import AIProviderError


class OllamaProvider:
    display_name = "Ollama"
    privacy_notice = "Kod bu bilgisayarda kalır"
    default_model = "huihui_ai/qwen2.5-coder-abliterate:7b"
    base_url = "http://127.0.0.1:11434"

    def _json_request(self, path: str, payload: dict | None = None, timeout: int = 10) -> dict:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(f"{self.base_url}{path}", data=data, headers=headers)
        try:
            with urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace").strip()
            raise AIProviderError(
                f"Ollama isteği başarısız ({error.code}): {detail or error.reason}"
            ) from error
        except URLError as error:
            raise AIProviderError(
                "Ollama'ya bağlanılamadı. Ollama uygulamasını başlatıp tekrar deneyin."
            ) from error
        except TimeoutError as error:
            raise AIProviderError("Ollama yanıtı zaman aşımına uğradı.") from error
        except json.JSONDecodeError as error:
            raise AIProviderError("Ollama geçerli bir JSON yanıtı döndürmedi.") from error
        if not isinstance(result, dict):
            raise AIProviderError("Ollama beklenmeyen bir yanıt döndürdü.")
        return result

    def list_models(self) -> list[str]:
        result = self._json_request("/api/tags")
        models = result.get("models")
        if not isinstance(models, list):
            raise AIProviderError("Ollama model listesi beklenen biçimde değil.")
        return [
            item["name"]
            for item in models
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]

    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> Iterator[str]:
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.2, "num_ctx": 8192, "num_predict": 768},
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(
            f"{self.base_url}/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            response = urlopen(request, timeout=180)
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace").strip()
            raise AIProviderError(
                f"Ollama isteği başarısız ({error.code}): {detail or error.reason}"
            ) from error
        except URLError as error:
            raise AIProviderError(
                "Ollama'ya bağlanılamadı. Ollama uygulamasını başlatıp tekrar deneyin."
            ) from error
        except TimeoutError as error:
            raise AIProviderError("Ollama yanıtı zaman aşımına uğradı.") from error

        with response:
            try:
                finished = False
                for line in response:
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError as error:
                        raise AIProviderError(
                            "Ollama geçersiz bir akış yanıtı döndürdü."
                        ) from error
                    if not isinstance(event, dict):
                        raise AIProviderError(
                            "Ollama beklenmeyen bir akış yanıtı döndürdü."
                        )
                    if event.get("error"):
                        raise AIProviderError(str(event["error"]))
                    message = event.get("message")
                    content = message.get("content") if isinstance(message, dict) else ""
                    if content:
                        if not isinstance(content, str):
                            raise AIProviderError("Ollama geçersiz içerik döndürdü.")
                        yield content
                    if event.get("done"):
                        finished = True
                        break
                if not finished:
                    raise AIProviderError("Ollama akışı tamamlanmadan sona erdi.")
            except OSError as error:
                raise AIProviderError(f"Ollama akışı kesildi: {error}") from error

    def complete(self, model: str, prompt: str) -> str:
        result = self._json_request(
            "/api/generate",
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.15, "num_ctx": 8192, "num_predict": 160},
            },
            timeout=90,
        )
        completion = result.get("response")
        if not isinstance(completion, str):
            raise AIProviderError("Ollama geçerli bir kod tamamlama yanıtı döndürmedi.")
        return completion
