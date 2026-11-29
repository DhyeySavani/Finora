from dataclasses import dataclass
import json
import logging
import re
from typing import Any, Protocol
from uuid import uuid4

import httpx
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.schemas.agent import AgentLLMOutput

logger = logging.getLogger(__name__)


class LLMConfigurationError(RuntimeError):
    """Raised when the LLM provider is not configured (e.g., missing API key or invalid config)."""


class LLMUnavailableError(RuntimeError):
    """Raised when the configured local or upstream LLM service is unreachable."""


class LLMModelNotFoundError(RuntimeError):
    """Raised when the configured LLM model is not installed or unavailable."""


class LLMRateLimitError(RuntimeError):
    """Raised when the upstream LLM provider rate-limits requests."""


class LLMTimeoutError(RuntimeError):
    """Raised when the upstream LLM provider times out."""


class LLMProviderError(RuntimeError):
    """Raised on upstream LLM API failures or unparseable responses."""


@dataclass(frozen=True)
class ToolCallRequest:
    """Normalized function tool call requested by the LLM."""

    call_id: str
    name: str
    arguments_json: str


@dataclass(frozen=True)
class LLMProviderTurnResult:
    """Normalized single-turn output from an LLM provider."""

    tool_calls: list[ToolCallRequest]
    structured_output: AgentLLMOutput | None
    raw_text: str | None
    response_id: str | None
    model: str


class LLMProvider(Protocol):
    """Abstraction over an LLM provider supporting Responses-style tool calling."""

    model: str

    def run_turn(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tool_calls: int,
    ) -> LLMProviderTurnResult:
        """Execute a single model turn and return tool calls or structured output."""


class OpenAIResponsesProvider:
    """Official OpenAI Responses API integration using `client.responses.parse`."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.model = self._settings.openai_model

    def _get_client(self) -> OpenAI:
        api_key = (self._settings.openai_api_key or "").strip()
        if not api_key:
            raise LLMConfigurationError(
                "OPENAI_API_KEY is not configured on the backend."
            )
        return OpenAI(
            api_key=api_key,
            timeout=self._settings.openai_timeout_seconds,
            max_retries=1,
        )

    def run_turn(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tool_calls: int,
    ) -> LLMProviderTurnResult:
        client = self._get_client()
        try:
            response = client.responses.parse(
                model=self.model,
                instructions=instructions,
                input=input_items,  # type: ignore[arg-type]
                tools=tools,  # type: ignore[arg-type]
                text_format=AgentLLMOutput,
                max_tool_calls=max_tool_calls,
                temperature=0.0,
                store=False,
            )
        except AuthenticationError as exc:
            logger.warning("OpenAI authentication failed (invalid API key).")
            raise LLMConfigurationError(
                "OpenAI authentication failed. Verify OPENAI_API_KEY configuration."
            ) from exc
        except RateLimitError as exc:
            logger.warning("OpenAI rate limit hit for model=%s", self.model)
            raise LLMRateLimitError(
                "LLM provider rate limit exceeded. Please retry shortly."
            ) from exc
        except APITimeoutError as exc:
            logger.warning("OpenAI request timed out for model=%s", self.model)
            raise LLMTimeoutError("LLM provider request timed out.") from exc
        except (APIConnectionError, APIError) as exc:
            logger.warning("OpenAI provider error for model=%s: %s", self.model, exc.__class__.__name__)
            raise LLMProviderError("Upstream LLM provider returned an error.") from exc

        tool_calls: list[ToolCallRequest] = []
        for item in getattr(response, "output", []) or []:
            if getattr(item, "type", None) == "function_call":
                tool_calls.append(
                    ToolCallRequest(
                        call_id=str(item.call_id),
                        name=str(item.name),
                        arguments_json=str(item.arguments or "{}"),
                    )
                )

        parsed: AgentLLMOutput | None = getattr(response, "output_parsed", None)
        raw_text: str | None = getattr(response, "output_text", None)

        usage = getattr(response, "usage", None)
        logger.info(
            "OpenAI Responses turn completed: response_id=%s model=%s tool_calls=%d total_tokens=%s",
            getattr(response, "id", None),
            self.model,
            len(tool_calls),
            getattr(usage, "total_tokens", None),
        )

        return LLMProviderTurnResult(
            tool_calls=tool_calls,
            structured_output=parsed,
            raw_text=raw_text,
            response_id=getattr(response, "id", None),
            model=self.model,
        )


def _strip_json_fences(raw: str) -> str:
    """Remove optional surrounding markdown code fences from model JSON text."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, count=1, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text, count=1)
    return text.strip()


def _parse_structured_output(raw: str | None) -> AgentLLMOutput | None:
    """Attempt strict Pydantic validation on raw JSON text, returning None on non-JSON prose."""
    if not raw or not raw.strip():
        return None
    cleaned = _strip_json_fences(raw)
    if not cleaned.startswith("{"):
        return None
    try:
        return AgentLLMOutput.model_validate_json(cleaned)
    except ValidationError:
        return None


def _convert_tools_to_ollama(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert internal OpenAI-style function schemas to Ollama `/api/chat` tool definitions."""
    ollama_tools: list[dict[str, Any]] = []
    for item in tools:
        ollama_tools.append(
            {
                "type": "function",
                "function": {
                    "name": item["name"],
                    "description": item["description"],
                    "parameters": item["parameters"],
                },
            }
        )
    return ollama_tools


def _convert_input_items_to_ollama_messages(
    instructions: str,
    input_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert Responses-style conversation items into Ollama `/api/chat` messages."""
    schema_hint = (
        "\n\nFINAL JSON FORMAT (output ONLY raw JSON when not calling a tool):\n"
        '{"answer": "Concise grounded answer", "data_as_of": "2026-10-26", '
        '"currency_breakdown": [{"currency": "USD", "amount": "18600.00", "invoice_count": 3, "rate_to_inr": "85.000000", "rate_effective_date": "2026-10-26"}], '
        '"warnings": [], "is_simulated_data": true}\n'
        'Keys: answer, data_as_of, currency_breakdown (USD/EUR/GBP/INR or []), warnings, is_simulated_data.'
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{instructions}{schema_hint}"}
    ]
    call_id_to_name: dict[str, str] = {}

    for item in input_items:
        role = item.get("role")
        item_type = item.get("type")

        if role in ("user", "assistant"):
            messages.append({"role": role, "content": str(item.get("content") or "")})
            continue

        if item_type == "function_call":
            call_id = str(item.get("call_id") or "")
            name = str(item.get("name") or "")
            if call_id and name:
                call_id_to_name[call_id] = name

            raw_args = item.get("arguments") or "{}"
            parsed_args: dict[str, Any] = {}
            if isinstance(raw_args, dict):
                parsed_args = raw_args
            elif isinstance(raw_args, str):
                try:
                    decoded = json.loads(raw_args)
                    if isinstance(decoded, dict):
                        parsed_args = decoded
                except json.JSONDecodeError:
                    parsed_args = {}

            tool_call_entry: dict[str, Any] = {
                "type": "function",
                "function": {"name": name, "arguments": parsed_args},
            }
            if call_id:
                tool_call_entry["id"] = call_id

            if (
                messages
                and messages[-1].get("role") == "assistant"
                and isinstance(messages[-1].get("tool_calls"), list)
                and not messages[-1].get("content")
            ):
                messages[-1]["tool_calls"].append(tool_call_entry)
            else:
                messages.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [tool_call_entry],
                    }
                )
            continue

        if item_type == "function_call_output":
            call_id = str(item.get("call_id") or "")
            tool_msg: dict[str, Any] = {
                "role": "tool",
                "content": str(item.get("output") or "{}"),
            }
            if call_id and call_id in call_id_to_name:
                tool_msg["tool_name"] = call_id_to_name[call_id]
            messages.append(tool_msg)

    return messages


class OllamaProvider:
    """Local Ollama `/api/chat` provider supporting native tool calling and JSON schema output."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.model = (self._settings.ollama_model or "").strip()
        self._base_url = (self._settings.ollama_base_url or "").strip().rstrip("/")
        self._transport = transport

    def _validate_config(self) -> None:
        if not self._base_url:
            raise LLMConfigurationError("OLLAMA_BASE_URL is not configured on the backend.")
        if not self.model:
            raise LLMConfigurationError("OLLAMA_MODEL is not configured on the backend.")

    def _post_chat(
        self,
        client: httpx.Client,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        endpoint = f"{self._base_url}/api/chat"
        try:
            response = client.post(endpoint, json=payload)
        except httpx.TimeoutException as exc:
            logger.warning("Ollama request timed out for model=%s", self.model)
            raise LLMTimeoutError("Local Ollama inference request timed out.") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "Ollama service unreachable at %s: %s",
                self._base_url,
                exc.__class__.__name__,
            )
            raise LLMUnavailableError(
                "Local Ollama service is unavailable. Verify Ollama is running and reachable."
            ) from exc

        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Configured Ollama model '{self.model}' was not found locally."
            )
        if response.status_code == 429:
            raise LLMRateLimitError("Local Ollama service rate-limited the request.")
        if response.status_code >= 400:
            err_detail = ""
            try:
                err_body = response.json()
                err_detail = str(err_body.get("error") or "")
            except ValueError:
                err_detail = ""
            if response.status_code == 400 and "not found" in err_detail.lower():
                raise LLMModelNotFoundError(
                    f"Configured Ollama model '{self.model}' was not found locally."
                )
            logger.warning(
                "Ollama HTTP error status=%d model=%s", response.status_code, self.model
            )
            raise LLMProviderError(
                f"Local Ollama service returned HTTP {response.status_code}."
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMProviderError("Local Ollama returned non-JSON response body.") from exc

        if not isinstance(data, dict) or not isinstance(data.get("message"), dict):
            raise LLMProviderError("Local Ollama response omitted expected 'message' object.")
        return data

    def _build_base_payload(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "keep_alive": self._settings.ollama_keep_alive,
            "options": {
                "temperature": 0.0,
                "num_ctx": self._settings.ollama_num_ctx,
                "num_predict": self._settings.ollama_num_predict,
            },
        }

    def run_turn(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tool_calls: int,
    ) -> LLMProviderTurnResult:
        self._validate_config()
        messages = _convert_input_items_to_ollama_messages(instructions, input_items)
        ollama_tools = _convert_tools_to_ollama(tools)

        payload = self._build_base_payload(messages)
        if ollama_tools:
            payload["tools"] = ollama_tools

        client_kwargs: dict[str, Any] = {"timeout": self._settings.ollama_timeout_seconds}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        with httpx.Client(**client_kwargs) as client:
            data = self._post_chat(client, payload)
            message = data["message"]
            raw_tool_calls = message.get("tool_calls") or []

            if raw_tool_calls:
                parsed_calls: list[ToolCallRequest] = []
                for idx, raw_tc in enumerate(raw_tool_calls[: max(1, max_tool_calls)]):
                    func = raw_tc.get("function") if isinstance(raw_tc, dict) else None
                    if not isinstance(func, dict) or not func.get("name"):
                        raise LLMProviderError(
                            "Local Ollama returned a malformed tool call object."
                        )
                    raw_args = func.get("arguments")
                    if isinstance(raw_args, dict):
                        args_json = json.dumps(raw_args)
                    elif isinstance(raw_args, str):
                        args_json = raw_args.strip() or "{}"
                    elif raw_args is None:
                        args_json = "{}"
                    else:
                        raise LLMProviderError(
                            "Local Ollama returned unsupported tool arguments type."
                        )

                    call_id = str(raw_tc.get("id") or f"ollama_{idx}_{uuid4().hex[:8]}")
                    parsed_calls.append(
                        ToolCallRequest(
                            call_id=call_id,
                            name=str(func["name"]),
                            arguments_json=args_json,
                        )
                    )

                logger.info(
                    "Ollama tool turn completed: model=%s tool_calls=%d total_duration_ns=%s",
                    self.model,
                    len(parsed_calls),
                    data.get("total_duration"),
                )
                return LLMProviderTurnResult(
                    tool_calls=parsed_calls,
                    structured_output=None,
                    raw_text=None,
                    response_id=None,
                    model=str(data.get("model") or self.model),
                )

            raw_content = str(message.get("content") or "").strip()
            parsed_output = _parse_structured_output(raw_content)

            if parsed_output is None:
                # Separate structured JSON synthesis pass without tools so schema format never
                # conflicts with tool calling while guaranteeing Pydantic AgentLLMOutput conformance.
                synthesis_messages = list(messages)
                if raw_content:
                    synthesis_messages.append({"role": "assistant", "content": raw_content})
                synthesis_messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Convert the verified answer into strict JSON matching the schema "
                            "(answer, data_as_of, currency_breakdown, warnings, is_simulated_data). "
                            "Preserve all tool-grounded figures accurately and set is_simulated_data=true."
                        ),
                    }
                )
                synth_payload = self._build_base_payload(synthesis_messages)
                synth_schema = AgentLLMOutput.model_json_schema()
                # Citations are attached deterministically from PostgreSQL retrieved hits
                if isinstance(synth_schema.get("properties"), dict):
                    synth_schema["properties"].pop("citations", None)
                synth_payload["format"] = synth_schema

                synth_data = self._post_chat(client, synth_payload)
                synth_content = str(synth_data["message"].get("content") or "").strip()
                parsed_output = _parse_structured_output(synth_content)
                if parsed_output is None:
                    raise LLMProviderError(
                        "Local Ollama output failed structured JSON schema validation."
                    )
                raw_content = synth_content
                data = synth_data

        logger.info(
            "Ollama structured turn completed: model=%s eval_count=%s total_duration_ns=%s",
            self.model,
            data.get("eval_count"),
            data.get("total_duration"),
        )
        return LLMProviderTurnResult(
            tool_calls=[],
            structured_output=parsed_output,
            raw_text=raw_content,
            response_id=None,
            model=str(data.get("model") or self.model),
        )


def build_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Instantiate the configured LLM provider without paid fallback."""
    cfg = settings or get_settings()
    provider_name = (cfg.llm_provider or "ollama").strip().lower()
    if provider_name == "ollama":
        return OllamaProvider(cfg)
    if provider_name == "openai":
        return OpenAIResponsesProvider(cfg)
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{cfg.llm_provider}'. Expected 'ollama' or 'openai'."
    )
