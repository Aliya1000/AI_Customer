import json
import math
import os
import re
from typing import Any, Callable, Dict, List, Optional

from backend.app.config import settings
from backend.app.llm.prompts import (
    COACHING_REPORT_PROMPT,
    SIMULATOR_PROMPT,
    TURN_ANALYSIS_PROMPT,
    KNOWLEDGE_QUERY_PROMPT,
    KNOWLEDGE_SELECTION_PROMPT,
    HISTORY_SUMMARY_PROMPT,
    customer_simulation_parser,
    turn_analysis_parser,
    knowledge_selection_parser,
    coaching_report_parser,
    extract_json_from_response,
    format_conversation_history,
    get_turn_guidance,
)
from backend.app.schemas.agent_outputs import (
    CustomerSimulationOutput,
    KnowledgeRecommendationOutput,
    Recommendation,
    TurnAnalysis,
)
from backend.app.schemas.report import CoachingReportResponse

def _get_field(obj: Any, key: str, default: Any = "") -> Any:
    """Helper to extract a field from a dict or object attribute."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _clean_content(content: Any) -> str:
    """Converts LLM response content into a clean string."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        # Handles list of content parts/blocks
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and "text" in part:
                parts.append(str(part["text"]))
            elif hasattr(part, "text"):
                parts.append(str(part.text))
        return "\n".join(parts)
    return str(content) if content is not None else ""


class LiveLLMService:
    """Calls exactly one configured live LLM provider and propagates its errors."""

    def __init__(self):
        self.provider = settings.llm_provider.strip().lower()
        if self.provider not in {"groq", "openai"}:
            raise RuntimeError(f"Unsupported LLM_PROVIDER '{self.provider}'")
        if not self._get_api_key(self.provider):
            raise RuntimeError(f"A live API key for LLM_PROVIDER='{self.provider}' is required")
        self.llm = self._get_llm_client(self.provider)

    def _get_api_key(self, provider: str) -> Optional[str]:
        """Retrieves and checks API key for provider."""
        key: Optional[str] = None
        if provider == "groq":
            key = settings.groq_api_key or os.environ.get("GROQ_API_KEY")
        elif provider == "openai":
            key = settings.openai_api_key or os.environ.get("OPENAI_API_KEY")
        
        if key and isinstance(key, str):
            k = key.strip()
            placeholder_markers = ("your_", "placeholder", "...", "<your", "example")
            if k and not any(marker in k.lower() for marker in placeholder_markers):
                return k
        return None

    def get_active_provider_name(self) -> str:
        return self.provider

    def _get_llm_client(self, provider: str) -> Any:
        """Instantiates client for the given provider."""
        key = self._get_api_key(provider)
        if not key:
            raise ValueError(f"No valid API key configured for provider '{provider}'")

        if provider == "groq":
            from langchain_groq import ChatGroq
            return ChatGroq(
                model=settings.groq_model,
                api_key=key,
                temperature=0.1,
            )
        elif provider == "openai":

            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                model="gpt-4o-mini",
                api_key=key,
                temperature=0.1,
            )
        else:
            raise ValueError(f"Unknown provider: {provider}")

    def _invoke_live_model(self, run_provider_fn: Callable[[str], Any]) -> Any:
        return run_provider_fn(self.provider)

    def generate_customer_turn(
        self,
        session: Any,
        messages: Optional[List[Any]] = None,
        conversation_summary: str = "",
        turn_number: Optional[int] = None,
    ) -> CustomerSimulationOutput:
        msgs = messages or []
        customer_turn = turn_number or (
            sum(1 for item in msgs if _get_field(item, "sender").lower() == "customer") + 1
        )
        prompt_values = {
            "product_name": _get_field(session, "product_name") or "Product",
            "product_context": _get_field(session, "product_context"),
            "customer_scenario": _get_field(session, "customer_scenario") or "General inquiry",
            "persona": _get_field(session, "persona") or "Patient",
            "emotional_progression": _get_field(session, "emotional_progression") or "stable",
            "turn_number": customer_turn,
            "turn_guidance": get_turn_guidance(
                _get_field(session, "persona"),
                _get_field(session, "emotional_progression"),
                customer_turn,
            ),
            "conversation_history": format_conversation_history(msgs),
            "conversation_summary": conversation_summary,
            "format_instructions": customer_simulation_parser.get_format_instructions(),
        }

        def run_provider(provider: str) -> CustomerSimulationOutput:
            response = (SIMULATOR_PROMPT | self._get_llm_client(provider)).invoke(prompt_values)
            raw_json = extract_json_from_response(_clean_content(response.content))
            data = json.loads(raw_json)
            data["turn_number"] = customer_turn
            return CustomerSimulationOutput.model_validate(data)

        return self._invoke_live_model(run_provider)

    def analyze_customer_message(
        self,
        session: Any,
        customer_message: str,
        messages: Optional[List[Any]] = None,
        conversation_summary: str = "",
    ) -> TurnAnalysis:
        prompt_values = {
            "product_name": _get_field(session, "product_name") or "Product",
            "product_context": _get_field(session, "product_context"),
            "customer_message": customer_message,
            "conversation_summary": conversation_summary,
            "conversation_history": format_conversation_history(messages),
            "format_instructions": turn_analysis_parser.get_format_instructions(),
        }

        def run_provider(provider: str) -> TurnAnalysis:
            response = (TURN_ANALYSIS_PROMPT | self._get_llm_client(provider)).invoke(prompt_values)
            return turn_analysis_parser.parse(
                extract_json_from_response(_clean_content(response.content))
            )

        return self._invoke_live_model(run_provider)

    def rewrite_knowledge_query(
        self,
        session: Any,
        customer_message: str,
        messages: Optional[List[Any]] = None,
        conversation_summary: str = "",
    ) -> str:
        prompt_values = {
            "product_name": _get_field(session, "product_name") or "Product",
            "product_context": _get_field(session, "product_context"),
            "customer_message": customer_message,
            "conversation_summary": conversation_summary,
            "conversation_history": format_conversation_history(messages),
        }

        def run_provider(provider: str) -> str:
            response = (KNOWLEDGE_QUERY_PROMPT | self._get_llm_client(provider)).invoke(prompt_values)
            query = _clean_content(response.content).strip().strip('"')
            if not query:
                raise ValueError("The knowledge query rewriter returned an empty query")
            return query

        return self._invoke_live_model(run_provider)

    def build_knowledge_recommendation(
        self,
        session: Any,
        customer_message: str,
        query_used: str,
        chunks: List[Dict[str, Any]],
        messages: Optional[List[Any]] = None,
        conversation_summary: str = "",
    ) -> KnowledgeRecommendationOutput:
        if not chunks:
            return KnowledgeRecommendationOutput(
                query_used=query_used,
                no_relevant_result=True,
                summary="",
                recommendations=[],
            )

        chunk_context = [
            {
                "chunk_id": str(chunk.get("id") or chunk.get("chunk_id") or ""),
                "source": str(chunk.get("source") or "unknown"),
                "score": chunk.get("score", 0.0),
                "content": str(chunk.get("content") or chunk.get("snippet") or ""),
                "metadata": chunk.get("metadata") or {},
            }
            for chunk in chunks
        ]
        prompt_values = {
            "query_used": query_used,
            "product_name": _get_field(session, "product_name") or "Product",
            "conversation_summary": conversation_summary,
            "customer_message": customer_message,
            "chunks": json.dumps(chunk_context, ensure_ascii=False),
            "format_instructions": knowledge_selection_parser.get_format_instructions(),
        }

        def run_provider(provider: str) -> KnowledgeRecommendationOutput:
            response = (KNOWLEDGE_SELECTION_PROMPT | self._get_llm_client(provider)).invoke(prompt_values)
            selected = knowledge_selection_parser.parse(
                extract_json_from_response(_clean_content(response.content))
            )
            by_id = {chunk["chunk_id"]: chunk for chunk in chunk_context if chunk["chunk_id"]}
            recommendations = []
            seen = set()
            for choice in selected.recommendations:
                chunk = by_id.get(choice.chunk_id)
                if chunk is None or choice.chunk_id in seen:
                    continue
                seen.add(choice.chunk_id)
                metadata = chunk["metadata"]
                source = chunk["source"]
                title = str(metadata.get("title") or metadata.get("document_title") or source.rsplit("/", 1)[-1])
                section = str(metadata.get("section") or metadata.get("page") or "")
                score = self._normalize_relevance_score(chunk["score"])
                recommendations.append(Recommendation(
                    chunk_id=choice.chunk_id,
                    title=title,
                    source=source,
                    section=section,
                    snippet=chunk["content"][:700],
                    relevance_score=score,
                    type=choice.type,
                    reason=choice.reason,
                ))
            if selected.no_relevant_result:
                recommendations = []
            summary = selected.summary.strip() if recommendations else ""
            valid_citations = {
                f"[{chunk['source']}#{chunk['chunk_id']}]"
                for chunk in chunk_context
                if chunk["chunk_id"]
            }
            summary_citations = re.findall(r"\[[^\]]+#[^\]]+\]", summary)
            if summary and (
                not summary_citations
                or any(citation not in valid_citations for citation in summary_citations)
            ):
                summary = ""
            return KnowledgeRecommendationOutput(
                query_used=query_used,
                recommendations=recommendations,
                no_relevant_result=selected.no_relevant_result or not recommendations,
                summary=summary,
            )

        return self._invoke_live_model(run_provider)

    @staticmethod
    def _normalize_relevance_score(score: Any) -> float:
        try:
            numeric_score = float(score)
        except (TypeError, ValueError):
            return 0.0
        if 0.0 <= numeric_score <= 1.0:
            return numeric_score
        return 1.0 / (1.0 + math.exp(-max(min(numeric_score, 30.0), -30.0)))

    def summarize_conversation_history(
        self,
        existing_summary: str,
        older_messages: Optional[List[Any]],
    ) -> str:
        prompt_values = {
            "existing_summary": existing_summary or "(none)",
            "older_history": format_conversation_history(older_messages),
        }

        def run_provider(provider: str) -> str:
            response = (HISTORY_SUMMARY_PROMPT | self._get_llm_client(provider)).invoke(prompt_values)
            summary = _clean_content(response.content).strip()
            if not summary:
                raise ValueError("Conversation summarization returned empty content")
            return summary[:2000]

        return self._invoke_live_model(run_provider)

    def generate_customer_reply(
        self,
        session: Any,
        messages: Optional[List[Any]] = None,
    ) -> str:
        """Compatibility helper returning the text from the structured simulator output."""
        return self.generate_customer_turn(session, messages).customer_message

    def generate_coaching_report(
        self,
        session: Any,
        messages: Optional[List[Any]] = None,
    ) -> CoachingReportResponse:
        """
        Generates comprehensive CoachingReportResponse via a live LLM provider.
        Evaluates full conversation against professional customer support standards.
        """
        msgs = messages or []
        session_id = str(_get_field(session, "session_id") or "sess-default")
        product_name = _get_field(session, "product_name") or "Product"
        customer_scenario = _get_field(session, "customer_scenario") or "General inquiry"
        persona = _get_field(session, "persona") or "Patient"
        conversation_summary = _get_field(session, "conversation_summary") or ""
        summary_through_id = _get_field(session, "summary_through_message_id")
        if summary_through_id:
            summarized_index = next(
                (
                    index for index, item in enumerate(msgs)
                    if _get_field(item, "message_id") == summary_through_id
                ),
                None,
            )
            if summarized_index is not None:
                msgs = msgs[summarized_index + 1 :]

        formatted_history = format_conversation_history(msgs)
        format_instructions = coaching_report_parser.get_format_instructions()

        prompt_values = {
            "session_id": session_id,
            "product_name": product_name,
            "customer_scenario": customer_scenario,
            "persona": persona,
            "conversation_summary": conversation_summary,
            "conversation_history": formatted_history,
            "format_instructions": format_instructions,
        }

        def run_provider(provider: str) -> CoachingReportResponse:
            client = self._get_llm_client(provider)
            chain = COACHING_REPORT_PROMPT | client
            response = chain.invoke(prompt_values)
            raw_text = _clean_content(response.content)
            json_str = extract_json_from_response(raw_text)

            data = json.loads(json_str)
            short_id = session_id.split("-")[-1] if "-" in session_id else session_id[:8]
            report_data = {
                **data,
                "report_id": data.get("report_id") or f"REP-{short_id.upper()}",
                "session_id": session_id,
            }
            return CoachingReportResponse.model_validate(report_data)

        return self._invoke_live_model(run_provider)
