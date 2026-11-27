from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

DecimalTwoDpStr = Annotated_Amount = Decimal


class AgentCurrencyAmount(BaseModel):
    """Structured currency figure grounded in tool outputs."""

    model_config = ConfigDict(extra="forbid")

    currency: Literal["USD", "EUR", "GBP", "INR"]
    amount: str = Field(..., description="Exact formatted monetary amount, e.g. '18600.00'.")
    invoice_count: int | None = Field(default=None, ge=0)
    rate_to_inr: str | None = Field(
        default=None,
        pattern=r"^\d+(?:\.\d{1,6})?$",
        description="Positive decimal FX rate without symbols or punctuation, e.g. '85.000000'.",
    )
    rate_effective_date: str | None = Field(
        default=None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Effective date YYYY-MM-DD.",
    )

    @field_validator("rate_to_inr", mode="before")
    @classmethod
    def _validate_rate_to_inr(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise ValueError("rate_to_inr must be a finite positive decimal.")
        if isinstance(value, (int, float, Decimal)):
            text = str(value).strip()
        elif isinstance(value, str):
            text = value.strip()
            if text == "":
                return None
        else:
            raise ValueError("rate_to_inr must be a decimal string or null.")

        if not re.fullmatch(r"\d+(?:\.\d{1,6})?", text):
            raise ValueError(
                "rate_to_inr must be a clean positive decimal (max 6 decimal places, no quotes or symbols)."
            )
        try:
            dec = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError("rate_to_inr is not a valid decimal.") from exc
        if not dec.is_finite() or dec <= 0:
            raise ValueError("rate_to_inr must be finite and greater than zero.")
        return text

    @field_validator("rate_effective_date", mode="before")
    @classmethod
    def _validate_rate_effective_date(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("rate_effective_date must be a YYYY-MM-DD date string or null.")
        text = value.strip()
        if text == "":
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError("rate_effective_date must use ISO YYYY-MM-DD format.")
        try:
            date.fromisoformat(text)
        except ValueError as exc:
            raise ValueError("rate_effective_date is not a valid calendar date.") from exc
        return text


class AgentDocumentCitation(BaseModel):
    """Server-validated document source citation backed by PostgreSQL document_chunks."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    chunk_id: UUID
    document_name: str = Field(..., min_length=1)
    source_filename: str | None = None
    doc_type: str = Field(..., min_length=1)
    chunk_index: int = Field(..., ge=0)
    page_number: int | None = Field(default=None, ge=1)
    section_title: str | None = None
    excerpt: str = Field(..., min_length=1)
    similarity_score: float | None = Field(default=None, ge=-1.0, le=1.0)
    is_demo_document: bool = True


class AgentLLMOutput(BaseModel):
    """Strict schema enforced on the LLM's final structured JSON output."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(..., min_length=1)
    data_as_of: str = Field(..., min_length=1)
    currency_breakdown: list[AgentCurrencyAmount]
    warnings: list[str]
    is_simulated_data: bool
    citations: list[AgentDocumentCitation] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    """Request payload for POST /api/v1/agent/chat."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: UUID | None = None


class AgentChatResponse(BaseModel):
    """Schema-validated response returned by POST /api/v1/agent/chat."""

    conversation_id: UUID
    answer: str
    data_as_of: str
    currency_breakdown: list[AgentCurrencyAmount]
    citations: list[AgentDocumentCitation] = Field(default_factory=list)
    tools_used: list[str]
    warnings: list[str]
    is_simulated_data: bool
    model: str
    created_at: datetime


class ConversationMessageSchema(BaseModel):
    """Persisted turn message returned by GET /api/v1/agent/conversations/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Literal["user", "assistant", "tool"]
    content: str
    tools_used: list[str] | None = None
    structured_payload: dict[str, Any] | None = None
    sequence_number: int
    created_at: datetime


class ConversationHistoryResponse(BaseModel):
    """Persistent conversation history payload."""

    conversation_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[ConversationMessageSchema]
