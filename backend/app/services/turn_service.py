import asyncio
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    from backend.app.llm.agents import IntentSentimentAnalysisAgent, KnowledgeRecommendationAgent
    from backend.app.llm.llm_service import LiveLLMService
    from backend.app.schemas.agent_outputs import CustomerSimulationOutput, TurnOutput
    from backend.app.services.rag_client import RAGServiceClient
    from backend.app.supabase_client import (
        MessageRepository,
        SessionRepository,
        TurnOutputRepository,
    )
except ImportError:
    from app.llm.agents import IntentSentimentAnalysisAgent, KnowledgeRecommendationAgent
    from app.llm.llm_service import LiveLLMService
    from app.schemas.agent_outputs import CustomerSimulationOutput, TurnOutput
    from app.services.rag_client import RAGServiceClient
    from app.supabase_client import MessageRepository, SessionRepository, TurnOutputRepository

logger = logging.getLogger(__name__)

HISTORY_TOKEN_LIMIT = 15_000
RECENT_HISTORY_TOKEN_BUDGET = 350
RECENT_MESSAGE_LIMIT = 8


def _field(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _message_text(message: Any) -> str:
    sender = str(_field(message, "sender", "unknown")).upper()
    content = str(_field(message, "message_text", ""))
    return f"{sender}: {content}"


def _estimated_tokens(messages: List[Any], summary: str = "") -> int:
    """Conservative token estimate for mixed English/Tamil chat when no tokenizer is installed."""
    combined = summary + "\n" + "\n".join(_message_text(message) for message in messages)
    return math.ceil(len(combined.encode("utf-8")) / 3)


class TurnService:
    """Compacts transcript context and runs/persists the two post-customer agents."""

    def __init__(
        self,
        llm_service: Optional[LiveLLMService] = None,
        rag_client: Optional[RAGServiceClient] = None,
        message_repo: Optional[MessageRepository] = None,
        session_repo: Optional[SessionRepository] = None,
        turn_output_repo: Optional[TurnOutputRepository] = None,
        sentiment_agent: Optional[IntentSentimentAnalysisAgent] = None,
        knowledge_agent: Optional[KnowledgeRecommendationAgent] = None,
    ):
        self.llm_service = llm_service or LiveLLMService()
        self.rag_client = rag_client or RAGServiceClient()
        self.sentiment_agent = sentiment_agent or IntentSentimentAnalysisAgent(self.llm_service)
        self.knowledge_agent = knowledge_agent or KnowledgeRecommendationAgent(
            self.llm_service,
            self.rag_client,
        )
        self.message_repo = message_repo or MessageRepository()
        self.session_repo = session_repo or SessionRepository()
        self.turn_output_repo = turn_output_repo or TurnOutputRepository(
            client=self.message_repo.client
        )

    async def compact_history(
        self,
        session: Any,
        messages: List[Dict[str, Any]],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        session_data = session if isinstance(session, dict) else session.model_dump()
        summary = str(session_data.get("conversation_summary") or "")
        summarized_through_id = session_data.get("summary_through_message_id")

        pending_messages = messages
        if summarized_through_id:
            last_summarized_index = next(
                (
                    index
                    for index, message in enumerate(messages)
                    if message.get("message_id") == summarized_through_id
                ),
                None,
            )
            if last_summarized_index is not None:
                pending_messages = messages[last_summarized_index + 1 :]

        if _estimated_tokens(pending_messages, summary) <= HISTORY_TOKEN_LIMIT:
            return session_data, pending_messages

        recent: List[Dict[str, Any]] = []
        for message in reversed(pending_messages[-RECENT_MESSAGE_LIMIT:]):
            candidate = [message, *recent]
            if recent and _estimated_tokens(candidate) > RECENT_HISTORY_TOKEN_BUDGET:
                break
            recent = candidate

        older = pending_messages[: len(pending_messages) - len(recent)]
        if not older:
            if _estimated_tokens(pending_messages) <= HISTORY_TOKEN_LIMIT:
                return session_data, pending_messages
            # A single oversized turn can be summarized too; its full text remains
            # in the messages table and is passed separately to the active agents.
            older = pending_messages
            recent = []

        new_summary = await asyncio.to_thread(
            self.llm_service.summarize_conversation_history,
            summary,
            older,
        )
        summary_through_id = older[-1].get("message_id")
        session_id = session_data.get("session_id")
        if session_id and summary_through_id:
            updated = self.session_repo.update_session(
                session_id,
                {
                    "conversation_summary": new_summary,
                    "summary_through_message_id": summary_through_id,
                },
            )
            if updated:
                session_data = updated
            else:
                session_data["conversation_summary"] = new_summary
                session_data["summary_through_message_id"] = summary_through_id
        else:
            session_data["conversation_summary"] = new_summary
            session_data["summary_through_message_id"] = summary_through_id

        logger.info(
            "Compacted conversation history for session %s to approximately %s tokens",
            session_data.get("session_id"),
            _estimated_tokens(recent, new_summary),
        )
        return session_data, recent

    async def process_customer_turn(
        self,
        session: Any,
        customer_message: Dict[str, Any],
        history: List[Dict[str, Any]],
        customer_simulation: Optional[CustomerSimulationOutput] = None,
    ) -> TurnOutput:
        session_data, compacted_history = await self.compact_history(session, history)
        message_id = str(customer_message["message_id"])
        customer_text = str(customer_message["message_text"])
        turn_number = sum(
            1 for item in history
            if str(_field(item, "sender", "")).lower() == "customer"
        )
        turn_number = max(turn_number, 1)
        prior_history = [
            item for item in compacted_history
            if item.get("message_id") != message_id
        ]
        summary = str(session_data.get("conversation_summary") or "")

        analysis_task = asyncio.to_thread(
            self.sentiment_agent.analyze,
            session_data,
            customer_text,
            prior_history,
            summary,
        )
        analysis, knowledge = await asyncio.gather(
            analysis_task,
            self.knowledge_agent.recommend(
                session_data,
                customer_text,
                prior_history,
                summary,
            ),
        )

        output = TurnOutput(
            message_id=message_id,
            turn_number=turn_number,
            customer_simulation=customer_simulation,
            turn_analysis=analysis,
            knowledge_recommendation=knowledge,
        )
        self.turn_output_repo.save_turn_output({
            "message_id": message_id,
            "session_id": str(session_data["session_id"]),
            "turn_number": turn_number,
            "customer_simulation": (
                customer_simulation.model_dump(mode="json") if customer_simulation else None
            ),
            "turn_analysis": analysis.model_dump(mode="json"),
            "knowledge_recommendation": knowledge.model_dump(mode="json"),
        })
        logger.info(
            "Customer turn %s (%s): intent=%s, emotion=%s, frustration=%s/10, "
            "satisfaction=%s, recommendations=%s, no_relevant_result=%s",
            turn_number,
            message_id,
            analysis.intent,
            analysis.emotion,
            analysis.frustration_level,
            analysis.satisfaction_trend,
            len(knowledge.recommendations),
            knowledge.no_relevant_result,
        )
        return output

    def list_turn_outputs(self, session_id: str) -> List[TurnOutput]:
        rows = self.turn_output_repo.list_for_session(session_id)
        return [
            TurnOutput(
                message_id=row["message_id"],
                turn_number=row["turn_number"],
                customer_simulation=row.get("customer_simulation"),
                turn_analysis=row["turn_analysis"],
                knowledge_recommendation=row["knowledge_recommendation"],
            )
            for row in rows
        ]
