"""Pydantic schemas for the Customer Simulation Agent module."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


ScenarioKey = Literal[
    "damaged_product",
    "delayed_refund",
    "repeated_login_failure",
    "payment_failure",
    "order_cancellation",
    "delivery_delay",
    "wrong_product_received",
    "product_not_working",
]

PersonalityType = Literal[
    "angry",
    "polite",
    "confused",
    "impatient",
    "frustrated",
]

DifficultyLevel = Literal["easy", "medium", "hard"]
SimulationStatus = Literal["created", "active", "completed"]
SimulationSender = Literal["customer", "trainee", "system"]
LlmMode = Literal["openai", "demo"]

SCENARIO_ALIASES: Dict[str, str] = {
    "damaged product": "damaged_product",
    "delayed refund": "delayed_refund",
    "repeated login failure": "repeated_login_failure",
    "payment failure": "payment_failure",
    "order cancellation": "order_cancellation",
    "delivery delay": "delivery_delay",
    "wrong product received": "wrong_product_received",
    "product not working": "product_not_working",
}


class ScenarioDefinition(BaseModel):
    key: ScenarioKey
    title: str
    category: str
    summary: str
    default_product: str
    recommended_difficulty: DifficultyLevel


class PersonalityDefinition(BaseModel):
    key: PersonalityType
    label: str
    description: str
    initial_emotion: str
    base_emotion_score: int = Field(ge=0, le=100)


class DifficultyDefinition(BaseModel):
    key: DifficultyLevel
    label: str
    description: str
    response_complexity: str
    detail_reveal_pace: str


class CustomerProfileSchema(BaseModel):
    profile_id: str
    user_id: str = "default-trainee"
    customer_code: str
    customer_name: str
    product_name: str
    order_id: str
    customer_issue: str
    previous_interaction_history: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: str


class SimulationMessageSchema(BaseModel):
    message_id: str
    simulation_id: str
    user_id: str = "default-trainee"
    sender: SimulationSender
    message_text: str
    emotion_state: Optional[str] = None
    revealed_clue: Optional[str] = None
    model_used: Optional[str] = None
    timestamp: str


class SimulationSessionCreate(BaseModel):
    scenario_key: ScenarioKey
    personality: PersonalityType
    difficulty: DifficultyLevel
    product_name: Optional[str] = None
    allow_demo_mode: bool = True

    @field_validator("scenario_key", mode="before")
    @classmethod
    def normalize_scenario(cls, v: Any) -> Any:
        if isinstance(v, str):
            norm = v.strip().lower().replace("-", "_")
            if norm in SCENARIO_ALIASES:
                return SCENARIO_ALIASES[norm]
            return norm.replace(" ", "_")
        return v

    @field_validator("personality", "difficulty", mode="before")
    @classmethod
    def normalize_lower(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower()
        return v


class TraineeMessageRequest(BaseModel):
    message_text: str = Field(min_length=1, max_length=4000)

    @field_validator("message_text", mode="after")
    @classmethod
    def reject_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("message_text cannot be empty or whitespace-only")
        return cleaned


class SimulationEvaluationSchema(BaseModel):
    score: int = Field(ge=0, le=100)
    grade: str
    summary: str
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(default_factory=list)
    emotion_delta: int = 0
    trainee_turns: int = 0
    evaluation_mode: LlmMode = "demo"


class KBSuggestionItem(BaseModel):
    title: str
    source: str
    snippet: str
    relevance_score: float = Field(ge=0.0, le=1.0)


class KBSuggestionsResponse(BaseModel):
    simulation_id: str
    rag_connected: bool
    source_label: str
    indexed_documents: List[Dict[str, Any]] = Field(default_factory=list)
    articles: List[KBSuggestionItem] = Field(default_factory=list)
    suggested_replies: List[str] = Field(default_factory=list)
    action_checklist: List[str] = Field(default_factory=list)


class SimulationSessionSchema(BaseModel):
    simulation_id: str
    user_id: str
    profile_id: str
    scenario_key: ScenarioKey
    scenario_title: str
    scenario_details: Dict[str, Any] = Field(default_factory=dict)
    personality: PersonalityType
    difficulty: DifficultyLevel
    current_emotion: str
    emotion_score: int = Field(ge=0, le=100)
    revealed_stage: int = Field(ge=0)
    status: SimulationStatus
    llm_mode: LlmMode
    evaluation_report: Optional[SimulationEvaluationSchema] = None
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    created_at: str
    updated_at: str
    profile: Optional[CustomerProfileSchema] = None
    messages: List[SimulationMessageSchema] = Field(default_factory=list)


class SimulationDashboardStatsSchema(BaseModel):
    total_simulations: int
    completed_simulations: int
    active_simulations: int
    average_score: float
    best_score: int
    emotion_recovery_rate: float
    score_trend: List[Dict[str, Any]] = Field(default_factory=list)
    scenario_breakdown: List[Dict[str, Any]] = Field(default_factory=list)
    recent_sessions: List[SimulationSessionSchema] = Field(default_factory=list)


class SimulationStartResponse(BaseModel):
    session: SimulationSessionSchema
    opening_message: SimulationMessageSchema
    llm_mode: LlmMode
    notice: Optional[str] = None


class SimulationTurnResponse(BaseModel):
    session: SimulationSessionSchema
    trainee_message: SimulationMessageSchema
    customer_reply: SimulationMessageSchema
    emotion_changed: bool
    previous_emotion: str
    current_emotion: str
    llm_mode: LlmMode
    notice: Optional[str] = None


class SimulationConfigResponse(BaseModel):
    scenarios: List[ScenarioDefinition]
    personalities: List[PersonalityDefinition]
    difficulties: List[DifficultyDefinition]
    openai_configured: bool
    openai_model: str
    active_mode: LlmMode
    demo_notice: Optional[str] = None
