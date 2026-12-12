from typing import Literal, Optional

from pydantic import BaseModel, Field


CustomerEmotion = Literal["calm", "confused", "worried", "frustrated", "angry", "satisfied"]
ConversationState = Literal["continuing", "resolved", "escalated", "abandoned"]
SatisfactionTrend = Literal["improving", "stable", "declining"]
CustomerIntent = Literal[
    "billing_issue",
    "refund_request",
    "refund_status",
    "delivery_delay",
    "technical_problem",
    "account_access",
    "cancellation",
    "complaint",
    "general_inquiry",
    "other",
]


class CustomerSimulationOutput(BaseModel):
    customer_message: str = Field(min_length=1)
    turn_number: int = Field(ge=1)
    current_emotion: CustomerEmotion
    conversation_state: ConversationState


class TurnAnalysis(BaseModel):
    intent: CustomerIntent
    emotion: CustomerEmotion
    frustration_level: int = Field(ge=0, le=10)
    satisfaction_trend: SatisfactionTrend
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = Field(min_length=1)


class RecommendationSelection(BaseModel):
    chunk_id: str
    type: str
    reason: str = Field(min_length=1)


class KnowledgeSelection(BaseModel):
    summary: str = ""
    no_relevant_result: bool
    recommendations: list[RecommendationSelection] = Field(default_factory=list)


class Recommendation(BaseModel):
    chunk_id: str
    title: str
    source: str
    section: str = ""
    snippet: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    type: str
    reason: str


class KnowledgeRecommendationOutput(BaseModel):
    query_used: str
    recommendations: list[Recommendation] = Field(default_factory=list)
    no_relevant_result: bool
    summary: str = ""


class TurnOutput(BaseModel):
    message_id: str
    turn_number: int = Field(ge=1)
    customer_simulation: Optional[CustomerSimulationOutput] = None
    turn_analysis: TurnAnalysis
    knowledge_recommendation: KnowledgeRecommendationOutput
