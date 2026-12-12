"""Live LLM query rewriting for hybrid search."""

from dataclasses import dataclass

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from ..config import settings


@dataclass
class RewrittenQuery:
    original_query: str
    rewritten_query: str


class QueryRewriter:
    def __init__(self):
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Rewrite the user's message as a concise, specific search query. Preserve product names, dates, issue details, and technical terms. Return only the query."),
            ("human", "{question}"),
        ])
        if settings.llm_provider == "groq":
            if not settings.groq_api_key or "your_" in settings.groq_api_key.lower() or "..." in settings.groq_api_key:
                raise RuntimeError("GROQ_API_KEY is required because LLM_PROVIDER=groq")
            from langchain_groq import ChatGroq
            model = ChatGroq(model=settings.groq_vlm_model, temperature=0, api_key=settings.groq_api_key)
        elif settings.llm_provider == "openai":
            if not settings.openai_api_key or "your_" in settings.openai_api_key.lower() or "..." in settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is required because LLM_PROVIDER=openai")
            from langchain_openai import ChatOpenAI
            model = ChatOpenAI(model=settings.openai_model_name, temperature=0, api_key=settings.openai_api_key)
        else:
            raise RuntimeError(f"Unsupported LLM_PROVIDER '{settings.llm_provider}'")
        self._chain = prompt | model | StrOutputParser()

    def rewrite(self, query: str) -> RewrittenQuery:
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Cannot rewrite an empty search query")
        rewritten = self._chain.invoke({"question": cleaned}).strip()
        if not rewritten:
            raise RuntimeError("The configured LLM returned an empty rewritten query")
        return RewrittenQuery(original_query=cleaned, rewritten_query=rewritten)
