from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.orchestrator import (
    ConversationNotFoundError,
    MaxToolIterationsError,
    get_conversation_with_messages,
    run_agent_chat,
)
from app.agent.provider import (
    LLMConfigurationError,
    LLMModelNotFoundError,
    LLMProvider,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    build_llm_provider,
)
from app.db.session import get_db
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    ConversationHistoryResponse,
    ConversationMessageSchema,
)

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


def get_llm_provider() -> LLMProvider:
    """Dependency returning the configured LLM provider (Ollama local by default)."""
    return build_llm_provider()


@router.post("/chat", response_model=AgentChatResponse)
def agent_chat_endpoint(
    payload: AgentChatRequest,
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
) -> AgentChatResponse:
    """Run read-only tool-calling financial agent turn with persistent PostgreSQL memory."""
    try:
        return run_agent_chat(
            db,
            provider=provider,
            user_message=payload.message,
            conversation_id=payload.conversation_id,
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc
    except (LLMConfigurationError, LLMUnavailableError, LLMModelNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except MaxToolIterationsError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while persisting conversation state.",
        ) from exc


@router.get("/conversations/{conversation_id}", response_model=ConversationHistoryResponse)
def get_conversation_endpoint(
    conversation_id: UUID,
    db: Session = Depends(get_db),
) -> ConversationHistoryResponse:
    """Retrieve persisted multi-turn conversation messages from PostgreSQL."""
    try:
        conv, messages = get_conversation_with_messages(
            db, conversation_id=conversation_id
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    return ConversationHistoryResponse(
        conversation_id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[ConversationMessageSchema.model_validate(m) for m in messages],
    )
