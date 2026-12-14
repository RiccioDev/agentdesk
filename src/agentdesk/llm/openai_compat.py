"""Cliente para qualquer API compativel com OpenAI (OpenAI, Groq, DeepSeek,
OpenRouter, Ollama, vLLM...). Um so codigo serve todos.
"""

from __future__ import annotations

import httpx

from .base import ComposeRequest, LLMError, build_messages, parse_bubbles


class OpenAICompatibleProvider:
    """Configuravel por base_url: nao fica preso a um fornecedor."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 45.0,
        temperature: float = 0.7,
        attempts: int = 2,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.attempts = attempts
        self._client = client

    def _post(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            response = client.post(
                f"{self.base_url}/chat/completions", json=payload, headers=headers
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except httpx.HTTPError as exc:
            raise LLMError(f"falha de rede no provedor de LLM: {exc}") from exc
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"resposta inesperada do provedor: {exc}") from exc
        finally:
            if self._client is None:
                client.close()

    def compose(self, request: ComposeRequest) -> list[str]:
        feedback: tuple[str, ...] = request.feedback
        last_error: Exception | None = None
        for _ in range(self.attempts):
            pedido = request
            if feedback:
                pedido = ComposeRequest(
                    contact_name=request.contact_name,
                    kind=request.kind,
                    label=request.label,
                    language=request.language,
                    voice=request.voice,
                    is_first_contact=request.is_first_contact,
                    context=request.context,
                    feedback=feedback,
                )
            try:
                return parse_bubbles(self._post(build_messages(pedido)))
            except LLMError as exc:
                last_error = exc
                feedback = ("resposta fora do formato JSON pedido",)
        raise LLMError(str(last_error) if last_error else "sem resposta do provedor")
