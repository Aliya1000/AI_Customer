import asyncio
from typing import Any, List, Optional

try:
    from backend.app.llm.llm_service import LiveLLMService
    from backend.app.schemas.agent_outputs import KnowledgeRecommendationOutput, TurnAnalysis
except ImportError:
    from app.llm.llm_service import LiveLLMService
    from app.schemas.agent_outputs import KnowledgeRecommendationOutput, TurnAnalysis


class IntentSentimentAnalysisAgent:
    def __init__(self, llm_service: Optional[LiveLLMService] = None):
        self.llm_service = llm_service or LiveLLMService()

    def analyze(
        self,
        session: Any,
        customer_message: str,
        history: Optional[List[Any]] = None,
        conversation_summary: str = "",
    ) -> TurnAnalysis:
        return self.llm_service.analyze_customer_message(
            session=session,
            customer_message=customer_message,
            messages=history,
            conversation_summary=conversation_summary,
        )


class KnowledgeRecommendationAgent:
    def __init__(
        self,
        llm_service: Optional[LiveLLMService] = None,
        rag_client: Optional[Any] = None,
    ):
        self.llm_service = llm_service or LiveLLMService()
        if rag_client is None:
            try:
                from backend.app.services.rag_client import RAGServiceClient
            except ImportError:
                from app.services.rag_client import RAGServiceClient
            rag_client = RAGServiceClient()
        self.rag_client = rag_client

    async def recommend(
        self,
        session: Any,
        customer_message: str,
        history: Optional[List[Any]] = None,
        conversation_summary: str = "",
    ) -> KnowledgeRecommendationOutput:
        query_used = await asyncio.to_thread(
            self.llm_service.rewrite_knowledge_query,
            session,
            customer_message,
            history,
            conversation_summary,
        )
        retrieval = await self.rag_client.retrieve_recommendation_context(
            query=query_used,
            session_id=str(session.get("session_id") if isinstance(session, dict) else session.session_id),
            top_k=5,
            rewrite_query=False,
            summarize=False,
        )
        return await asyncio.to_thread(
            self.llm_service.build_knowledge_recommendation,
            session,
            customer_message,
            query_used,
            retrieval.get("chunks", []),
            history,
            conversation_summary,
        )
