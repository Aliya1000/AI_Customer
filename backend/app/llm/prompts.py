import json
import re
from typing import Any, List, Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser

from backend.app.schemas.agent_outputs import (
    CustomerSimulationOutput,
    KnowledgeSelection,
    TurnAnalysis,
)
from backend.app.schemas.report import CoachingReportCreate


def _get_field(obj: Any, key: str, default: Any = "") -> Any:
    """Helper to extract a field from a dict or object attribute."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def extract_json_from_response(text: str) -> str:
    """
    Extracts raw JSON string from an LLM response.
    Handles markdown code fences (```json ... ``` or ``` ... ```) as well as
    bare JSON surrounded by explanatory text.
    """
    if not text:
        return ""
    text = text.strip()
    
    # 1. Match code fence ```json ... ``` or ``` ... ```
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    
    # 2. Match outer curly braces {...}
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1].strip()
    
    return text


def format_conversation_history(messages: Optional[List[Any]]) -> str:
    """Formats a list of message objects or dicts into a readable transcript."""
    if not messages:
        return "(No prior conversation messages. This is the customer's opening message.)"
    
    lines = []
    for msg in messages:
        sender = _get_field(msg, "sender") or _get_field(msg, "role", "unknown")
        text = _get_field(msg, "message_text") or _get_field(msg, "text") or _get_field(msg, "content", "")
        role_label = "Customer" if sender.lower() == "customer" else "Employee"
        lines.append(f"[{role_label}]: {text}")
    
    return "\n".join(lines)


def format_rag_context(rag_chunks: Optional[List[Any]]) -> str:
    """Formats retrieved RAG chunks into structured documentation context."""
    if not rag_chunks:
        return "(No relevant knowledge base documentation retrieved for this turn.)"
    
    formatted = []
    for idx, chunk in enumerate(rag_chunks, start=1):
        source = _get_field(chunk, "source", "knowledge_base")
        score = _get_field(chunk, "score", 0.0)
        try:
            score_val = float(score)
        except (ValueError, TypeError):
            score_val = 0.0
        content = _get_field(chunk, "content") or _get_field(chunk, "snippet", "")
        formatted.append(f"Document {idx} [Source: {source} | Score: {score_val:.2f}]:\n{content}")
    
    return "\n\n".join(formatted)


def get_turn_guidance(persona: Optional[str], emotional_progression: Optional[str], turn_number: int) -> str:
    """Describes the configured emotional path without overriding conversation evidence."""
    prog = (emotional_progression or "stable").lower()
    p = (persona or "Standard").capitalize()

    if prog == "escalating_to_calm":
        return "Start upset, then calm only when the representative's actions credibly resolve the issue."
    elif prog == "calm_to_frustrated":
        return "Start calm and become more frustrated only when the issue remains unresolved or support repeats failed steps."
    else:  # stable or default
        if p == "Angry":
            return "Maintain a firm, demanding, and indignant tone. Insist on prompt resolution."
        elif p == "Impatient":
            return "Keep answers brief, concise, and hurried. Push for quick answers without long diagnostics."
        elif p == "Confused":
            return "Express uncertainty, confusion about technical steps, and ask for simple step-by-step guidance."
        elif p == "Patient":
            return "Be courteous, polite, and cooperative. Follow suggestions step by step with thanks."
        else:
            return "Be straightforward, reasonable, and clear about your needs."


# Parsers
customer_simulation_parser = PydanticOutputParser(pydantic_object=CustomerSimulationOutput)
turn_analysis_parser = PydanticOutputParser(pydantic_object=TurnAnalysis)
knowledge_selection_parser = PydanticOutputParser(pydantic_object=KnowledgeSelection)
coaching_report_parser = PydanticOutputParser(pydantic_object=CoachingReportCreate)


# Customer Simulator Prompt
SIMULATOR_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "You are a customer communicating with a customer support representative.\n"
        "Roleplay strictly as the customer with the assigned persona, scenario, and emotional progression.\n"
        "Stay completely in character. Do NOT explain that you are an AI or simulator.\n"
        "Respond naturally as a human customer would in a live chat interaction.\n"
        "Set current_emotion from calm, confused, worried, frustrated, angry, satisfied.\n"
        "Set conversation_state from continuing, resolved, escalated, abandoned.\n"
        "React to the employee's latest response and whether it actually fixes the issue. If the problem remains "
        "unresolved, repeated, or delayed, let frustration rise naturally over turns; if a credible fix is confirmed, "
        "let the customer calm down or become satisfied. Never claim resolution without customer-visible evidence.\n"
        "Return only JSON matching the supplied schema.\n\n"
        "Persona Definitions:\n"
        "- Patient: Polite, cooperative, willing to try troubleshooting steps, appreciative of help.\n"
        "- Impatient: Hurried, curt, avoids lengthy diagnostics, wants an immediate fix or replacement.\n"
        "- Confused: Non-technical, overwhelmed by jargon, misinterprets technical terms, asks for clarification.\n"
        "- Angry: Highly frustrated, upset about defects or poor quality, demands immediate action or compensation.\n"
        "- Standard: Reasonable, balanced, direct, polite everyday consumer."
    )),
    ("user", (
        "### Customer Profile:\n"
        "- Product: {product_name}\n"
        "- Scenario: {customer_scenario}\n"
        "- Persona: {persona}\n"
        "- Progression: {emotional_progression}\n"
        "- Current Turn: {turn_number}\n"
        "- Emotional Posture: {turn_guidance}\n\n"
        "### Conversation Memory:\n{conversation_summary}\n\n"
        "### Conversation History:\n"
        "{conversation_history}\n\n"
        "Write the customer's next reply to the representative's latest message. If there is no prior message, open the conversation by describing the issue from the scenario.\n"
        "Use the conversation memory and recent transcript. The turn_number must exactly match the supplied value.\n"
        "Schema instructions: {format_instructions}"
    )),
])


TURN_ANALYSIS_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "You are the internal intent and sentiment analysis agent for a customer support conversation. "
        "Classify the latest customer message using the recent transcript and conversation memory. "
        "Do not infer satisfaction from the employee's intent; use the customer's expressed response. "
        "Return only valid JSON matching the schema."
    )),
    ("user", (
        "Product: {product_name}\nProduct details: {product_context}\n"
        "Customer message: {customer_message}\nConversation memory: {conversation_summary}\n"
        "Recent transcript:\n{conversation_history}\n\n"
        "Use intent values: billing_issue, refund_request, refund_status, delivery_delay, technical_problem, "
        "account_access, cancellation, complaint, general_inquiry, other.\n"
        "Use emotion values: calm, confused, worried, frustrated, angry, satisfied.\n"
        "Frustration scale: 0-2 calm, 3-4 mildly annoyed, 5-6 clearly frustrated, "
        "7-8 very frustrated, 9-10 likely to leave or escalate.\n"
        "Satisfaction trend is relative to earlier customer turns: improving, stable, or declining; use stable when no earlier customer turn exists.\n"
        "Schema instructions: {format_instructions}"
    )),
])


KNOWLEDGE_QUERY_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Rewrite a customer support message as a concise knowledge-base search query. "
        "Use the product, product details, conversation memory, and latest customer message. "
        "Preserve exact issue details, order dates, model names, error codes, and requested outcomes. "
        "Return only the query text, with no explanation."
    )),
    ("user", (
        "Product: {product_name}\nProduct details: {product_context}\n"
        "Conversation memory: {conversation_summary}\nRecent transcript:\n{conversation_history}\n"
        "Latest customer message: {customer_message}"
    )),
])


KNOWLEDGE_SELECTION_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "You are the knowledge recommendation agent. Select only chunks that directly answer or guide the "
        "customer's current issue. Every recommendation must refer to an exact chunk_id from the supplied list. "
        "Do not invent policies, sections, facts, sources, or IDs. If no chunk is relevant, set "
        "no_relevant_result=true and return no recommendations. Write a short summary grounded only in chunks, "
        "with inline citations in the exact form [source#chunk_id]. Use recommendation types policy, "
        "troubleshooting, product_guide, faq, or other. Return only JSON matching the schema."
    )),
    ("user", (
        "Search query: {query_used}\nProduct: {product_name}\n"
        "Conversation memory: {conversation_summary}\nCustomer message: {customer_message}\n"
        "Retrieved chunks:\n{chunks}\n\nSchema instructions: {format_instructions}"
    )),
])


HISTORY_SUMMARY_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Compress customer support history into durable context for future turns. Preserve the customer's "
        "issue, product, order/date details, steps tried and outcomes, promises made, unresolved questions, "
        "emotion changes, and whether the problem was resolved. Do not add facts. Keep the summary under "
        "180 words and return only the summary."
    )),
    ("user", (
        "Existing conversation memory:\n{existing_summary}\n\n"
        "Older messages to incorporate:\n{older_history}"
    )),
])


# Coaching Report Prompt
COACHING_REPORT_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "You are a senior customer experience quality auditor and coaching director.\n"
        "Analyze the entire transcript of a customer support conversation.\n"
        "Evaluate the employee's empathy, problem-solving, adherence to policy, clarity, and de-escalation.\n\n"
        "You MUST return a single valid JSON object strictly matching the required schema.\n"
        "Do not include any text or markdown wrappers outside the JSON object."
    )),
    ("user", (
        "### Session Context:\n"
        "- Session ID: {session_id}\n"
        "- Product: {product_name}\n"
        "- Customer Scenario: {customer_scenario}\n"
        "- Customer Persona: {persona}\n\n"
        "### Conversation Memory:\n{conversation_summary}\n\n"
        "### Conversation Transcript:\n"
        "{conversation_history}\n\n"
        "### Schema Format Instructions:\n"
        "{format_instructions}\n\n"
        "Respond with the coaching evaluation JSON object:"
    )),
])
