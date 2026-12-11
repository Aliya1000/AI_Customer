from typing import List
from pydantic import BaseModel, Field


class Article(BaseModel):
    title: str
    source: str
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    snippet: str


class FAQ(BaseModel):
    question: str
    answer: str


class QueryAnalysisOutput(BaseModel):
    summary: str
    intent: str
    sentiment: str


class KnowledgeRetrievalOutput(BaseModel):
    summary: str
    articles: List[Article] = Field(default_factory=list)
    faqs: List[FAQ] = Field(default_factory=list)
    troubleshooting_steps: List[str] = Field(default_factory=list)


class AgentOutputs(BaseModel):
    query_analysis: QueryAnalysisOutput
    knowledge_retrieval: KnowledgeRetrievalOutput
