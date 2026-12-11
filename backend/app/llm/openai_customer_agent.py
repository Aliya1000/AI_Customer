"""OpenAI-powered Customer Simulation Agent with explicit error handling and labelled Demo Mode."""

from dataclasses import dataclass
import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

try:
    from backend.app.config import settings
    from backend.app.schemas.customer_simulation import SimulationEvaluationSchema
    from backend.app.services.customer_simulation_profiles import (
        DIFFICULTY_MAP,
        PERSONALITY_MAP,
        SCENARIO_MAP,
    )
except ImportError:
    from app.config import settings
    from app.schemas.customer_simulation import SimulationEvaluationSchema
    from app.services.customer_simulation_profiles import (
        DIFFICULTY_MAP,
        PERSONALITY_MAP,
        SCENARIO_MAP,
    )

logger = logging.getLogger("backend.app.llm.openai_customer_agent")


class CustomerAgentError(Exception):
    """Explicit error raised when OpenAI API is configured but fails."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass
class GeneratedCustomerTurn:
    reply_text: str
    emotion_state: str
    emotion_score: int
    revealed_clue: Optional[str]
    revealed_stage: int
    llm_mode: str
    model_used: str


def resolve_openai_api_key() -> Optional[str]:
    """Reads OPENAI_API_KEY from settings or environment, ignoring template placeholders."""
    raw = settings.openai_api_key or os.environ.get("OPENAI_API_KEY")
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    lowered = cleaned.lower()
    if (
        lowered.startswith("your_")
        or lowered.startswith("sk-your")
        or lowered in {"sk-...", "placeholder", "none"}
    ):
        return None
    return cleaned


def is_openai_configured() -> bool:
    return resolve_openai_api_key() is not None


def _clamp_score(value: Any, fallback: int) -> int:
    try:
        num = int(value)
        return max(0, min(100, num))
    except (TypeError, ValueError):
        return fallback


def _build_system_prompt(
    session: Dict[str, Any],
    profile: Dict[str, Any],
    is_opening: bool,
) -> str:
    scenario = SCENARIO_MAP[session["scenario_key"]]
    personality = PERSONALITY_MAP[session["personality"]]
    difficulty = DIFFICULTY_MAP[session["difficulty"]]

    hidden_details: List[str] = profile.get("hidden_details") or []
    revealed_stage = int(session.get("revealed_stage", 0))
    remaining_clues = hidden_details[revealed_stage:]

    history_lines = "\n".join(
        f"- [{item.get('date')}] {item.get('channel')}: {item.get('summary')}"
        for item in (profile.get("previous_interaction_history") or [])
    )

    difficulty_rules = {
        "easy": (
            "EASY difficulty: Be cooperative and clear. Provide requested details when asked, "
            "and respond positively to standard empathy and clear explanations."
        ),
        "medium": (
            "MEDIUM difficulty: Be realistic and moderately guarded. Reveal one hidden detail at a time "
            "only when the trainee asks relevant follow-up questions or shows genuine care."
        ),
        "hard": (
            "HARD difficulty: Be challenging and realistic. Do not volunteer all facts upfront. "
            "Push back on generic templates, ask sharp follow-up questions about timelines/policies, "
            "and only calm down after concrete empathy AND specific verifiable action."
        ),
    }[difficulty.key]

    return f"""You are roleplaying strictly as a human customer contacting customer support.
CRITICAL RULES:
1. Act ONLY as the customer. NEVER act as a support agent, coach, or AI assistant.
2. Never say you are an AI, language model, or simulation.
3. Keep all customer profile facts 100% consistent throughout the conversation.
4. Reveal hidden issue details GRADUALLY (at most ONE new detail per turn, only when the trainee asks relevant questions or earned trust—never dump everything at once).
5. Adjust your emotional state naturally based on the trainee's reply:
   - Genuine empathy + clear concrete action lowers anger/frustration and raises emotion_score.
   - Generic/robotic replies, blame, or ignoring your question worsens emotion and lowers emotion_score.
6. Never repeat a previous message verbatim; stay focused on the trainee's latest reply.

CUSTOMER PROFILE (MUST REMAIN CONSISTENT):
- Name: {profile['customer_name']}
- Customer ID: {profile['customer_code']}
- Product: {profile['product_name']}
- Order ID: {profile['order_id']}
- Core Issue: {profile['customer_issue']}
- Previous Interaction History:
{history_lines or '- None recorded'}

SCENARIO & PERSONA SETTINGS:
- Scenario: {scenario.title} ({scenario.summary})
- Personality: {personality.label} — {personality.description}
- Current Emotion: {session.get('current_emotion', personality.initial_emotion)} (score {session.get('emotion_score', personality.base_emotion_score)}/100)
- {difficulty_rules}

GRADUAL CLUE REVELATION:
- Already revealed stage count: {revealed_stage} of {len(hidden_details)}
- Unrevealed facts you may reveal gradually (choose at most ONE if relevant now, or null if not yet earned/asked):
{json.dumps(remaining_clues, ensure_ascii=False)}

TASK:
{"Write the opening message from the customer initiating this support chat. Introduce your problem naturally in character without dumping all hidden details yet." if is_opening else "Write the customer's next reply directly answering the trainee's latest message."}

Return ONLY a valid JSON object with keys:
{{
  "reply": "string (1-4 natural sentences in character as the customer)",
  "emotion": "string (one or two lowercase words, e.g. 'angry', 'frustrated', 'cautious', 'reassured', 'calm', 'confused', 'impatient', 'satisfied')",
  "emotion_score": integer 0-100 (higher = calmer/happier),
  "revealed_clue": "string or null (exact unrevealed fact you disclosed in this turn, else null)"
}}"""


def _format_openai_messages(
    system_prompt: str,
    history: List[Dict[str, Any]],
    is_opening: bool,
) -> List[Dict[str, str]]:
    msgs: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if is_opening or not history:
        msgs.append(
            {
                "role": "user",
                "content": "Start the support chat now with your opening customer message.",
            }
        )
        return msgs

    for item in history[-20:]:
        sender = (item.get("sender") or "").lower()
        text = item.get("message_text") or ""
        if not text:
            continue
        # From the customer model's perspective, past customer messages are assistant turns
        # and trainee support agent messages are user turns.
        role = "assistant" if sender == "customer" else "user"
        msgs.append({"role": role, "content": text})

    if msgs[-1]["role"] != "user":
        msgs.append({"role": "user", "content": "Please respond as the customer."})
    return msgs


def _evaluate_trainee_tone(trainee_text: str) -> Tuple[int, bool, bool]:
    """Scores trainee empathy and actionable specificity for emotion progression."""
    low = trainee_text.lower()
    empathy_hits = sum(
        1
        for kw in (
            "sorry",
            "apologize",
            "understand",
            "frustrat",
            "happy to help",
            "glad to help",
            "appreciate your patience",
            "completely understand",
        )
        if kw in low
    )
    action_hits = sum(
        1
        for kw in (
            "order",
            "refund",
            "replace",
            "tracking",
            "verify",
            "reset",
            "unlock",
            "cancel",
            "label",
            "credit",
            "expedite",
            "check",
            "email",
            "account",
            "photo",
            "serial",
            "business day",
            "hours",
        )
        if kw in low
    )
    dismissive = any(
        kw in low for kw in ("not my fault", "cannot help", "wait longer", "read the manual", "calm down")
    )
    delta = (empathy_hits * 7) + (min(action_hits, 3) * 6) - (18 if dismissive else 0)
    return delta, empathy_hits > 0, action_hits > 0


def _generate_demo_turn(
    session: Dict[str, Any],
    profile: Dict[str, Any],
    history: List[Dict[str, Any]],
    is_opening: bool,
) -> GeneratedCustomerTurn:
    """Clearly-labelled Demo Mode used ONLY when OPENAI_API_KEY is unconfigured."""
    personality = session["personality"]
    difficulty = session["difficulty"]
    scenario_key = session["scenario_key"]
    current_score = int(session.get("emotion_score", PERSONALITY_MAP[personality].base_emotion_score))
    current_emotion = session.get("current_emotion", PERSONALITY_MAP[personality].initial_emotion)
    revealed_stage = int(session.get("revealed_stage", 0))
    hidden_details: List[str] = profile.get("hidden_details") or []

    if is_opening:
        openers = {
            "angry": f"This is ridiculous! I'm {profile['customer_name']} (Order {profile['order_id']}). {profile['customer_issue']} How are you fixing this today?!",
            "polite": f"Hello! My name is {profile['customer_name']}, and I'm reaching out about order {profile['order_id']}. {profile['customer_issue']} Could you please help me look into this?",
            "confused": f"Hi there, I'm {profile['customer_name']} and I'm honestly a bit lost here. For order {profile['order_id']}, {profile['customer_issue']} I'm not sure what I'm supposed to do next.",
            "impatient": f"Hi, {profile['customer_name']} here—order {profile['order_id']}. Quick question because I'm short on time: {profile['customer_issue']} What's the fastest fix?",
            "frustrated": f"Hi, I'm {profile['customer_name']} (Order {profile['order_id']}). I've already dealt with delays on this: {profile['customer_issue']} I really need someone to actually solve this.",
        }
        return GeneratedCustomerTurn(
            reply_text=openers[personality],
            emotion_state=current_emotion,
            emotion_score=current_score,
            revealed_clue=None,
            revealed_stage=revealed_stage,
            llm_mode="demo",
            model_used="demo-mode-no-openai-key",
        )

    last_trainee = ""
    for m in reversed(history):
        if (m.get("sender") or "").lower() == "trainee":
            last_trainee = m.get("message_text") or ""
            break

    delta, has_empathy, has_action = _evaluate_trainee_tone(last_trainee)
    if difficulty == "hard":
        delta = delta - 6 if not (has_empathy and has_action) else delta - 2
    elif difficulty == "easy":
        delta += 6

    new_score = max(5, min(98, current_score + delta))
    if new_score >= 78:
        new_emotion = "reassured" if personality in ("angry", "frustrated") else "calm"
    elif new_score >= 55:
        new_emotion = "cautious" if difficulty == "hard" else "cooperative"
    elif new_score >= 35:
        new_emotion = "impatient" if personality == "impatient" else "frustrated"
    else:
        new_emotion = "angry"

    revealed_clue: Optional[str] = None
    next_stage = revealed_stage
    should_reveal = (
        revealed_stage < len(hidden_details)
        and (difficulty == "easy" or has_action or has_empathy or len(history) >= 3)
    )
    if should_reveal:
        revealed_clue = hidden_details[revealed_stage]
        next_stage = revealed_stage + 1

    t_low = last_trainee.lower()
    if any(w in t_low for w in ("order", "id", "number", "verify", "account", "confirm")):
        ack = f"Sure, my customer ID is {profile['customer_code']} and the order is {profile['order_id']}."
    elif any(w in t_low for w in ("refund", "replace", "ship", "label", "cancel", "reset", "unlock")):
        ack = "Okay, I appreciate you moving directly toward a concrete resolution."
    elif not has_empathy and personality in ("angry", "frustrated"):
        ack = "Honestly, that sounds a bit generic and doesn't show you've looked at what happened with my order."
    else:
        ack = "Thanks for checking on that."

    clue_part = f" Also, {revealed_clue}" if revealed_clue else ""
    if difficulty == "hard" and new_score < 65:
        closing = " Exactly how many hours or business days will this take, and will I get written confirmation?"
    elif new_score >= 78:
        closing = f" That gives me confidence—please send the confirmation for {profile['product_name']} when ready."
    elif scenario_key == "confused" or personality == "confused":
        closing = " Could you walk me through the exact next step clearly?"
    else:
        closing = " What do you need from me next to wrap this up?"

    reply_text = f"{ack}{clue_part}{closing}".strip()
    return GeneratedCustomerTurn(
        reply_text=reply_text,
        emotion_state=new_emotion,
        emotion_score=new_score,
        revealed_clue=revealed_clue,
        revealed_stage=next_stage,
        llm_mode="demo",
        model_used="demo-mode-no-openai-key",
    )


class OpenAICustomerAgent:
    """Generates customer simulation replies using the OpenAI API or labelled Demo Mode."""

    def generate_turn(
        self,
        session: Dict[str, Any],
        profile: Dict[str, Any],
        history: List[Dict[str, Any]],
        is_opening: bool = False,
        allow_demo_mode: bool = True,
    ) -> GeneratedCustomerTurn:
        api_key = resolve_openai_api_key()
        if not api_key:
            if not allow_demo_mode:
                raise CustomerAgentError(
                    status_code=503,
                    code="openai_not_configured",
                    message="OPENAI_API_KEY is not configured and demo mode is disabled.",
                )
            logger.info("OPENAI_API_KEY not configured; running labelled Demo Mode for simulation %s", session.get("simulation_id"))
            return _generate_demo_turn(session, profile, history, is_opening=is_opening)

        system_prompt = _build_system_prompt(session, profile, is_opening=is_opening)
        messages = _format_openai_messages(system_prompt, history, is_opening=is_opening)
        model_name = settings.openai_model or "gpt-4o-mini"

        try:
            from openai import (
                APIConnectionError,
                APIError,
                APITimeoutError,
                AuthenticationError,
                OpenAI,
                RateLimitError,
            )
        except ImportError as exc:
            raise CustomerAgentError(
                status_code=500,
                code="openai_sdk_missing",
                message="Python 'openai' package is not installed on the backend.",
            ) from exc

        client = OpenAI(api_key=api_key, timeout=settings.openai_timeout_seconds)

        try:
            completion = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=0.75,
                max_tokens=320,
                response_format={"type": "json_object"},
            )
        except AuthenticationError as exc:
            raise CustomerAgentError(
                status_code=502,
                code="openai_auth_error",
                message="OpenAI API authentication failed. Please verify OPENAI_API_KEY.",
            ) from exc
        except RateLimitError as exc:
            raise CustomerAgentError(
                status_code=429,
                code="openai_rate_limit",
                message="OpenAI API rate limit or quota exceeded. Please retry shortly.",
            ) from exc
        except APITimeoutError as exc:
            raise CustomerAgentError(
                status_code=504,
                code="openai_timeout",
                message="OpenAI API request timed out while generating customer response.",
            ) from exc
        except (APIConnectionError, APIError) as exc:
            raise CustomerAgentError(
                status_code=502,
                code="openai_api_error",
                message=f"OpenAI API error: {exc}",
            ) from exc
        except Exception as exc:
            raise CustomerAgentError(
                status_code=502,
                code="openai_unexpected_error",
                message=f"Unexpected error communicating with OpenAI API: {exc}",
            ) from exc

        content = ""
        if completion.choices and completion.choices[0].message:
            content = (completion.choices[0].message.content or "").strip()

        if not content:
            raise CustomerAgentError(
                status_code=502,
                code="openai_empty_response",
                message="OpenAI returned an empty response.",
            )

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise CustomerAgentError(
                status_code=502,
                code="openai_invalid_json",
                message="OpenAI returned an invalid non-JSON customer response.",
            ) from exc

        reply_text = str(parsed.get("reply") or "").strip()
        if not reply_text:
            raise CustomerAgentError(
                status_code=502,
                code="openai_invalid_payload",
                message="OpenAI response did not contain a valid customer reply.",
            )

        emotion_state = str(parsed.get("emotion") or session.get("current_emotion") or "neutral").strip().lower()[:60]
        emotion_score = _clamp_score(
            parsed.get("emotion_score"),
            int(session.get("emotion_score", 50)),
        )
        raw_clue = parsed.get("revealed_clue")
        revealed_clue = str(raw_clue).strip() if raw_clue and str(raw_clue).strip().lower() != "null" else None

        current_stage = int(session.get("revealed_stage", 0))
        hidden_count = len(profile.get("hidden_details") or [])
        next_stage = min(hidden_count, current_stage + 1) if revealed_clue else current_stage

        return GeneratedCustomerTurn(
            reply_text=reply_text,
            emotion_state=emotion_state,
            emotion_score=emotion_score,
            revealed_clue=revealed_clue,
            revealed_stage=next_stage,
            llm_mode="openai",
            model_used=model_name,
        )

    def generate_evaluation(
        self,
        session: Dict[str, Any],
        profile: Dict[str, Any],
        history: List[Dict[str, Any]],
        allow_demo_mode: bool = True,
    ) -> SimulationEvaluationSchema:
        """Evaluates trainee performance at the end of a simulation."""
        personality = PERSONALITY_MAP[session["personality"]]
        initial_score = personality.base_emotion_score
        final_score = int(session.get("emotion_score", initial_score))
        emotion_delta = final_score - initial_score
        trainee_msgs = [
            m.get("message_text", "")
            for m in history
            if (m.get("sender") or "").lower() == "trainee"
        ]
        trainee_turns = len(trainee_msgs)

        api_key = resolve_openai_api_key()
        if not api_key:
            if not allow_demo_mode:
                raise CustomerAgentError(
                    status_code=503,
                    code="openai_not_configured",
                    message="OPENAI_API_KEY is not configured and demo mode is disabled.",
                )
            return _evaluate_demo_session(
                session=session,
                profile=profile,
                trainee_msgs=trainee_msgs,
                emotion_delta=emotion_delta,
                trainee_turns=trainee_turns,
            )

        try:
            from openai import (
                APIConnectionError,
                APIError,
                APITimeoutError,
                AuthenticationError,
                OpenAI,
                RateLimitError,
            )
        except ImportError as exc:
            raise CustomerAgentError(
                status_code=500,
                code="openai_sdk_missing",
                message="Python 'openai' package is not installed on the backend.",
            ) from exc

        transcript = "\n".join(
            f"[{m.get('sender', 'unknown').upper()}]: {m.get('message_text', '')}"
            for m in history
        )
        eval_prompt = (
            "You are a practical customer support coach evaluating a trainee's live simulation.\n"
            f"Scenario: {session.get('scenario_title')} | Personality: {session.get('personality')} | Difficulty: {session.get('difficulty')}\n"
            f"Customer: {profile.get('customer_name')} | Product: {profile.get('product_name')} | Order: {profile.get('order_id')}\n"
            f"Emotion Shift: {initial_score} -> {final_score} (delta {emotion_delta:+d})\n"
            f"Clues Discovered: {session.get('revealed_stage', 0)}/{len(profile.get('hidden_details') or [])}\n\n"
            f"TRANSCRIPT:\n{transcript}\n\n"
            "Return ONLY valid JSON with:\n"
            '{"score": integer 0-100, "summary": "concise 1-2 sentence assessment", '
            '"strengths": ["2-3 concise items"], "weaknesses": ["1-3 concise items"], '
            '"improvement_suggestions": ["2-3 specific actionable tips"]}'
        )

        client = OpenAI(api_key=api_key, timeout=settings.openai_timeout_seconds)
        model_name = settings.openai_model or "gpt-4o-mini"
        try:
            completion = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": "Return concise, practical JSON coaching feedback."},
                    {"role": "user", "content": eval_prompt},
                ],
                temperature=0.3,
                max_tokens=450,
                response_format={"type": "json_object"},
            )
        except AuthenticationError as exc:
            raise CustomerAgentError(502, "openai_auth_error", "OpenAI API authentication failed during evaluation.") from exc
        except RateLimitError as exc:
            raise CustomerAgentError(429, "openai_rate_limit", "OpenAI API rate limit reached during evaluation.") from exc
        except APITimeoutError as exc:
            raise CustomerAgentError(504, "openai_timeout", "OpenAI evaluation timed out.") from exc
        except (APIConnectionError, APIError, Exception) as exc:
            raise CustomerAgentError(502, "openai_api_error", f"OpenAI evaluation error: {exc}") from exc

        raw = (completion.choices[0].message.content or "").strip() if completion.choices else ""
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CustomerAgentError(502, "openai_invalid_json", "OpenAI returned invalid JSON during evaluation.") from exc

        score = _clamp_score(parsed.get("score"), 70)
        return SimulationEvaluationSchema(
            score=score,
            grade=_score_to_grade(score),
            summary=str(parsed.get("summary") or "Simulation evaluated.").strip(),
            strengths=[str(x) for x in (parsed.get("strengths") or []) if x][:4],
            weaknesses=[str(x) for x in (parsed.get("weaknesses") or []) if x][:4],
            improvement_suggestions=[str(x) for x in (parsed.get("improvement_suggestions") or []) if x][:4],
            emotion_delta=emotion_delta,
            trainee_turns=trainee_turns,
            evaluation_mode="openai",
        )


def _score_to_grade(score: int) -> str:
    if score >= 90:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    return "D"


def _evaluate_demo_session(
    session: Dict[str, Any],
    profile: Dict[str, Any],
    trainee_msgs: List[str],
    emotion_delta: int,
    trainee_turns: int,
) -> SimulationEvaluationSchema:
    if trainee_turns == 0:
        return SimulationEvaluationSchema(
            score=20,
            grade="D",
            summary="Simulation ended before any trainee support response was sent.",
            strengths=["Session configured and launched successfully."],
            weaknesses=["No support replies sent to address the customer's issue."],
            improvement_suggestions=[
                "Greet the customer warmly and acknowledge their specific issue.",
                "Ask for verification details and propose a clear next step.",
            ],
            emotion_delta=emotion_delta,
            trainee_turns=0,
            evaluation_mode="demo",
        )

    combined = " ".join(trainee_msgs).lower()
    empathy_ok = any(k in combined for k in ("sorry", "apologize", "understand", "frustrat", "happy to help", "appreciate"))
    verify_ok = any(k in combined for k in ("order", "id", "verify", "confirm", "account", "email", "photo", "serial"))
    action_ok = any(k in combined for k in ("refund", "replace", "ship", "label", "cancel", "reset", "unlock", "credit", "expedite"))
    timeline_ok = any(k in combined for k in ("today", "hour", "business day", "minutes", "immediately", "24"))

    score = 52
    strengths: List[str] = []
    weaknesses: List[str] = []
    suggestions: List[str] = []

    if empathy_ok:
        score += 14
        strengths.append("Acknowledged the customer's situation with clear empathy.")
    else:
        weaknesses.append("Missed explicit empathy before moving to troubleshooting or policy.")
        suggestions.append("Open your first reply by validating the customer's frustration.")

    if verify_ok:
        score += 10
        strengths.append("Asked targeted verification questions to gather missing context.")
    else:
        weaknesses.append("Did not verify order/account identifiers early enough.")
        suggestions.append("Confirm order ID or account details before promising outcomes.")

    if action_ok:
        score += 12
        strengths.append("Proposed a concrete resolution action tailored to the scenario.")
    else:
        weaknesses.append("Response lacked a specific resolution step (e.g., replacement, refund, reset).")
        suggestions.append("State the exact action you will take right now to resolve the ticket.")

    if timeline_ok:
        score += 6
        strengths.append("Provided a clear SLA or expected timeline.")
    else:
        suggestions.append("Give a concrete timeframe (e.g., within 24 hours or 2 business days) to build trust.")

    revealed = int(session.get("revealed_stage", 0))
    if revealed >= 1:
        score += min(8, revealed * 3)
        strengths.append(f"Uncovered {revealed} hidden customer detail(s) through follow-up questions.")
    else:
        weaknesses.append("Did not probe enough to uncover underlying issue details.")
        suggestions.append("Ask focused follow-up questions to uncover root cause details before closing.")

    if emotion_delta > 0:
        score += min(8, emotion_delta // 3)
        strengths.append(f"Successfully improved customer mood (+{emotion_delta} emotion score).")
    elif emotion_delta < 0:
        score -= min(12, abs(emotion_delta) // 2)
        weaknesses.append(f"Customer sentiment worsened during chat ({emotion_delta} emotion score).")

    final_score = max(15, min(98, score))
    if not strengths:
        strengths.append("Engaged in the live customer conversation.")
    if not weaknesses:
        weaknesses.append("Minor polish possible on proactive confirmation messaging.")
    if not suggestions:
        suggestions.append("Try the Hard difficulty tier next to practice handling stricter pushback.")

    return SimulationEvaluationSchema(
        score=final_score,
        grade=_score_to_grade(final_score),
        summary=f"Completed {trainee_turns} support turn(s) for {session.get('scenario_title')} ({session.get('difficulty')} difficulty) with {profile.get('customer_name')}.",
        strengths=strengths[:3],
        weaknesses=weaknesses[:3],
        improvement_suggestions=suggestions[:3],
        emotion_delta=emotion_delta,
        trainee_turns=trainee_turns,
        evaluation_mode="demo",
    )
