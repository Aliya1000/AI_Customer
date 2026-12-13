#!/usr/bin/env python3
"""Run the customer-support evaluation dataset against one explicitly supplied API base."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = Path(__file__).with_name("test_dataset.json")
DEFAULT_OUTPUT = Path(__file__).with_name("results") / "agent_cycle_report.json"


class RequestRateLimiter:
    def __init__(self, requests_per_minute: int):
        if requests_per_minute < 1:
            raise ValueError("requests_per_minute must be at least 1")
        self.interval = 60.0 / requests_per_minute + 0.1
        self.next_request_at: float | None = None

    def wait(self) -> float:
        delay = 0.0
        if self.next_request_at is not None:
            delay = max(0.0, self.next_request_at - time.monotonic())
            if delay:
                time.sleep(delay)
        self.next_request_at = time.monotonic() + self.interval
        return round(delay * 1000, 2)


class ApiClient:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        request_log: list[dict[str, Any]] | None = None,
        rate_limiter: RequestRateLimiter | None = None,
        on_request: Callable[[], None] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.requests = request_log if request_log is not None else []
        self.rate_limiter = rate_limiter
        self.on_request = on_request

    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request_headers = {"Accept": "application/json"}
        if body is not None:
            request_headers["Content-Type"] = "application/json"
        if headers:
            request_headers.update(headers)
        req = urllib.request.Request(url, data=body, headers=request_headers, method=method)
        wait_ms = self.rate_limiter.wait() if self.rate_limiter else 0.0
        started = time.monotonic()
        record: dict[str, Any] = {
            "method": method,
            "url": url,
            "request": payload,
            "rate_limit_wait_ms": wait_ms,
        }
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
                record.update(
                    status_code=response.status,
                    duration_ms=round((time.monotonic() - started) * 1000, 2),
                    response=_decode_body(raw),
                )
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", errors="replace")
            record.update(
                status_code=error.code,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
                response=_decode_body(raw),
                error=f"HTTP {error.code}: {error.reason}",
            )
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            record.update(
                status_code=None,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
                response=None,
                error=f"{type(error).__name__}: {error}",
            )
        self.requests.append(record)
        print(
            f"[request {len(self.requests)}] {method} {url} "
            f"-> {record.get('status_code')} ({record['duration_ms']} ms)",
            flush=True,
        )
        if self.on_request:
            self.on_request()
        return record

    def create_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", "/api/sessions", payload)

    def send_message(self, session_id: str, message: str) -> dict[str, Any]:
        return self.request(
            "POST",
            f"/api/sessions/{session_id}/messages",
            {"sender": "employee", "message_text": message},
        )

    def end_session(self, session_id: str) -> dict[str, Any]:
        return self.request("POST", f"/api/sessions/{session_id}/end")


def _decode_body(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temporary:
        json.dump(report, temporary, indent=2, ensure_ascii=False)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(path)


def _response_body(record: dict[str, Any]) -> Any:
    return record.get("response")


def _is_success(record: dict[str, Any]) -> bool:
    return isinstance(record.get("status_code"), int) and 200 <= record["status_code"] < 300


def _configured_value(name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    for path in (ROOT / "backend" / ".env", ROOT / ".env"):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, raw_value = line.partition("=")
            if separator and key.strip() == name:
                configured = raw_value.strip()
                if (
                    len(configured) >= 2
                    and configured[0] == configured[-1]
                    and configured[0] in {"'", '"'}
                ):
                    configured = configured[1:-1]
                if configured:
                    return configured
    return None


def _create_session(
    client: ApiClient,
    mode: str,
    *,
    product_name: str,
    product_context: str,
    scenario: str,
    persona: str,
    progression: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    result = client.create_session(
        {
            "interaction_mode": mode,
            "product_name": product_name,
            "product_context": product_context,
            "customer_scenario": scenario,
            "persona": persona,
            "emotional_progression": progression,
        }
    )
    body = _response_body(result)
    session_id = body.get("session_id") if isinstance(body, dict) else None
    return result, body if session_id else None


def _failed_session_id(record: dict[str, Any]) -> str | None:
    """Extract an ID returned with a failed initial agent turn for cleanup."""
    body = _response_body(record)
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, dict) and detail.get("session_status") == "deleted":
        return None
    session_id = detail.get("session_id") if isinstance(detail, dict) else None
    return str(session_id) if session_id else None


def _turn_output(session: dict[str, Any]) -> dict[str, Any]:
    initial = session.get("initial_turn")
    return initial if isinstance(initial, dict) else {}


def _analysis(output: dict[str, Any]) -> dict[str, Any]:
    analysis = output.get("turn_analysis")
    return analysis if isinstance(analysis, dict) else {}


def _record_agent_turn(
    turn_number: int,
    source: str,
    request_response: dict[str, Any],
    customer_reply: dict[str, Any] | None,
    turn_output: dict[str, Any],
    employee_reply: str | None = None,
) -> dict[str, Any]:
    simulation = turn_output.get("customer_simulation")
    simulation = simulation if isinstance(simulation, dict) else {}
    analysis = _analysis(turn_output)
    recommendation = turn_output.get("knowledge_recommendation")
    recommendation = recommendation if isinstance(recommendation, dict) else None
    complete = bool(simulation and analysis and recommendation is not None)
    return {
        "turn_number": turn_number,
        "source": source,
        "employee_reply": employee_reply,
        "customer_reply": customer_reply,
        "customer_simulation": simulation or None,
        "turn_analysis": analysis or None,
        "knowledge_recommendation": recommendation,
        "agents_complete": complete,
        "request_response": request_response,
    }


def _run_agent_cycles(
    client: ApiClient,
    dataset: dict[str, Any],
    outcomes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    scenarios = {scenario["id"]: scenario for scenario in dataset["simulator"]["scenarios"]}
    suite = dataset["agent_cycle"]
    expected_turns = suite["customer_turns_per_session"]
    if outcomes is None:
        outcomes = []
    for session_case in suite["sessions"]:
        scenario = scenarios[session_case["scenario_id"]]
        replies = scenario["agent_replies"][session_case["script_variant"]]
        progression = (
            "escalating_to_calm"
            if session_case["script_variant"] == "empathetic_helpful"
            else "calm_to_frustrated"
        )
        conversation: dict[str, Any] = {
            "scenario_id": scenario["id"],
            "product_name": scenario["product_name"],
            "persona": session_case["persona"],
            "script_variant": session_case["script_variant"],
            "progression_requested": progression,
            "session_id": None,
            "create_response": None,
            "turns": [],
            "reviewers": suite["reviewers"],
            "status": "running",
        }
        outcomes.append(conversation)
        create_response, session = _create_session(
            client,
            "simulator",
            product_name=scenario["product_name"],
            product_context=scenario["product_context"],
            scenario=scenario["customer_scenario"],
            persona=session_case["persona"],
            progression=progression,
        )
        conversation["session_id"] = session.get("session_id") if session else None
        conversation["create_response"] = create_response
        if not session:
            conversation["status"] = "session_creation_failed"
            failed_session_id = _failed_session_id(create_response)
            if failed_session_id:
                conversation["session_id"] = failed_session_id
                conversation["end_response"] = client.end_session(failed_session_id)
            # An agent/provider failure makes the remaining cycles likely to
            # fail too. Stop early and keep the run within the configured cap.
            return outcomes

        initial_turn = _turn_output(session)
        simulation = initial_turn.get("customer_simulation")
        initial_customer = (
            {"message_text": simulation.get("customer_message"), "sender": "customer"}
            if isinstance(simulation, dict)
            else None
        )
        conversation["turns"].append(
            _record_agent_turn(
                1,
                "session_initial_turn",
                create_response,
                initial_customer,
                initial_turn,
            )
        )
        turn_failed = not conversation["turns"][0]["agents_complete"]
        if not turn_failed:
            for turn_number in range(2, expected_turns + 1):
                reply_index = turn_number - 2
                response = client.send_message(session["session_id"], replies[reply_index])
                body = _response_body(response)
                body = body if isinstance(body, dict) else {}
                output = body.get("turn_output")
                output = output if isinstance(output, dict) else {}
                customer_reply = body.get("simulated_customer_reply")
                customer_reply = customer_reply if isinstance(customer_reply, dict) else None
                turn = _record_agent_turn(
                    turn_number,
                    "employee_message",
                    response,
                    customer_reply,
                    output,
                    employee_reply=replies[reply_index],
                )
                conversation["turns"].append(turn)
                if not _is_success(response) or not turn["agents_complete"]:
                    turn_failed = True
                    break

        scored = [
            turn for turn in conversation["turns"]
            if turn.get("turn_analysis")
        ]
        initial_analysis = scored[0]["turn_analysis"] if scored else {}
        final_analysis = scored[-1]["turn_analysis"] if scored else {}
        initial_frustration = initial_analysis.get("frustration_level")
        final_frustration = final_analysis.get("frustration_level")
        initial_emotion = initial_analysis.get("emotion")
        final_emotion = final_analysis.get("emotion")
        frustration_delta = (
            final_frustration - initial_frustration
            if isinstance(initial_frustration, int) and isinstance(final_frustration, int)
            else None
        )
        if session_case["script_variant"] == "empathetic_helpful":
            progression_passed = (
                frustration_delta is not None and frustration_delta <= -2
            ) or final_emotion in {"calm", "satisfied"}
        else:
            emotion_rank = {
                "calm": 0,
                "satisfied": 0,
                "confused": 1,
                "worried": 1,
                "frustrated": 2,
                "angry": 3,
            }
            progression_passed = (
                frustration_delta is not None and frustration_delta >= 2
            ) or emotion_rank.get(final_emotion, 0) > emotion_rank.get(initial_emotion, 0)
        conversation["progression_check"] = {
            "initial_frustration": initial_frustration,
            "final_frustration": final_frustration,
            "frustration_delta": frustration_delta,
            "initial_emotion": initial_emotion,
            "final_emotion": final_emotion,
            "passed": progression_passed,
        }
        conversation["end_response"] = client.end_session(session["session_id"])
        conversation["status"] = (
            "completed"
            if not turn_failed
            and len(conversation["turns"]) == expected_turns
            and all(turn["agents_complete"] for turn in conversation["turns"])
            else "incomplete_agent_output"
        )
    return outcomes


def _run_simulator(client: ApiClient, dataset: dict[str, Any]) -> list[dict[str, Any]]:
    outcomes = []
    suite = dataset["simulator"]
    for scenario in suite["scenarios"]:
        for persona in scenario["personas"]:
            for variant, replies in scenario["agent_replies"].items():
                progression = (
                    "escalating_to_calm"
                    if variant == "empathetic_helpful"
                    else "calm_to_frustrated"
                )
                created, session = _create_session(
                    client,
                    "simulator",
                    product_name=scenario["product_name"],
                    product_context=scenario["product_context"],
                    scenario=scenario["customer_scenario"],
                    persona=persona,
                    progression=progression,
                )
                conversation = {
                    "scenario_id": scenario["id"],
                    "persona": persona,
                    "script_variant": variant,
                    "progression_requested": progression,
                    "create_response": created,
                    "session_id": session.get("session_id") if session else None,
                    "initial_turn": session.get("initial_turn") if session else None,
                    "turns": [],
                    "reviewers": suite["reviewers"],
                }
                if not session:
                    outcomes.append(conversation)
                    return outcomes

                initial_analysis = _analysis(_turn_output(session))
                initial_frustration = initial_analysis.get("frustration_level")
                initial_simulation = _turn_output(session).get("customer_simulation")
                initial_emotion = (
                    initial_simulation.get("current_emotion")
                    if isinstance(initial_simulation, dict)
                    else initial_analysis.get("emotion")
                )
                turn_failed = False
                for turn_number in range(suite["minimum_employee_turns"]):
                    result = client.send_message(session["session_id"], replies[turn_number])
                    response = _response_body(result)
                    turn_output = response.get("turn_output") if isinstance(response, dict) else None
                    turn_output = turn_output if isinstance(turn_output, dict) else {}
                    simulated = response.get("simulated_customer_reply") if isinstance(response, dict) else None
                    analysis = _analysis(turn_output)
                    conversation["turns"].append(
                        {
                            "turn_number": turn_number + 1,
                            "agent_reply": replies[turn_number],
                            "request_response": result,
                            "simulated_customer_reply": simulated,
                            "turn_output": turn_output,
                            "emotion": (
                                turn_output.get("customer_simulation", {}).get("current_emotion")
                                if isinstance(turn_output.get("customer_simulation"), dict)
                                else analysis.get("emotion")
                            ),
                            "frustration_level": analysis.get("frustration_level"),
                        }
                    )
                    if not _is_success(result):
                        turn_failed = True
                        break

                scored = [turn for turn in conversation["turns"] if turn["frustration_level"] is not None]
                last = scored[-1] if scored else {}
                final_frustration = last.get("frustration_level")
                emotions = [turn.get("emotion") for turn in scored]
                final_emotion = emotions[-1] if emotions else None
                delta = (
                    final_frustration - initial_frustration
                    if isinstance(final_frustration, int) and isinstance(initial_frustration, int)
                    else None
                )
                emotion_rank = {
                    "calm": 0,
                    "satisfied": 0,
                    "confused": 1,
                    "worried": 1,
                    "frustrated": 2,
                    "angry": 3,
                }
                moved_toward_calm = (
                    emotion_rank.get(final_emotion, 0)
                    < emotion_rank.get(initial_emotion, 0)
                )
                moved_toward_upset = (
                    emotion_rank.get(final_emotion, 0)
                    > emotion_rank.get(initial_emotion, 0)
                )
                if variant == "empathetic_helpful":
                    progression_passed = (
                        delta is not None and delta <= -2
                    ) or moved_toward_calm or final_emotion in {"calm", "satisfied"}
                else:
                    progression_passed = (
                        delta is not None and delta >= 2
                    ) or moved_toward_upset
                conversation["progression_check"] = {
                    "initial_frustration": initial_frustration,
                    "final_frustration": final_frustration,
                    "frustration_delta": delta,
                    "initial_emotion": initial_emotion,
                    "final_emotion": final_emotion,
                    "observed_emotions": emotions,
                    "passed": progression_passed,
                }
                conversation["end_response"] = client.end_session(session["session_id"])
                outcomes.append(conversation)
                if turn_failed:
                    return outcomes
    return outcomes


def _run_sentiment(client: ApiClient, dataset: dict[str, Any]) -> dict[str, Any]:
    cases = []
    for case in dataset["sentiment_intent"]["cases"]:
        created, session = _create_session(
            client,
            "manual",
            product_name="Customer Support Evaluation",
            product_context="Evaluation message; classify only the supplied customer message.",
            scenario=case["message"],
            persona="Standard",
        )
        output = _turn_output(session) if session else {}
        actual = _analysis(output)
        expected = case["expected"]
        row = {
            "id": case["id"],
            "message": case["message"],
            "expected": expected,
            "actual": {
                key: actual.get(key)
                for key in ("intent", "emotion", "frustration_level")
            },
            "request_response": created,
            "reviewer_a": None,
            "reviewer_b": None,
            "challenge": case.get("challenge"),
        }
        session_id = session.get("session_id") if session else None
        if session_id:
            row["end_response"] = client.end_session(session_id)
        for field in ("intent", "emotion", "frustration_level"):
            row[f"{field}_correct"] = row["actual"][field] == expected[field]
        row["frustration_within_one"] = (
            isinstance(row["actual"]["frustration_level"], int)
            and abs(row["actual"]["frustration_level"] - expected["frustration_level"]) <= 1
        )
        cases.append(row)
        if not _is_success(created):
            break

    total = len(cases)
    fields = ("intent", "emotion", "frustration_level")
    accuracy = {
        field: {
            "correct": sum(case[f"{field}_correct"] for case in cases),
            "total": total,
            "accuracy": (
                round(sum(case[f"{field}_correct"] for case in cases) / total, 4)
                if total
                else None
            ),
        }
        for field in fields
    }
    accuracy["frustration_within_one"] = {
        "correct": sum(case["frustration_within_one"] for case in cases),
        "total": total,
        "accuracy": (
            round(sum(case["frustration_within_one"] for case in cases) / total, 4)
            if total
            else None
        ),
    }
    mistakes = []
    for case in cases:
        for field in fields:
            if not case[f"{field}_correct"]:
                mistakes.append(
                    {
                        "case_id": case["id"],
                        "field": field,
                        "expected": case["expected"][field],
                        "actual": case["actual"][field],
                        "explanation": (
                            "Agent output differs from the dataset reference label; "
                            "two independent human labels are still required for adjudication."
                        ),
                    }
                )
    return {
        "cases": cases,
        "accuracy": accuracy,
        "mistakes": mistakes,
        "human_adjudication": "pending_two_independent_reviewers",
    }


def _run_retrieval(
    rag_client: ApiClient,
    dataset: dict[str, Any],
    session_id: str,
    internal_secret: str | None,
) -> dict[str, Any]:
    questions = dataset["retrieval"]["questions"]
    results = []
    headers = {"X-Session-ID": session_id}
    if internal_secret:
        headers["X-Internal-Secret"] = internal_secret
    for question in questions:
        for setting in dataset["retrieval"]["settings"]:
            payload = {
                "query": question["query"],
                "session_id": session_id,
                "alpha": 0.5,
                "top_k": setting["top_k"],
                "rewrite_query": setting["rewrite_query"],
                "summarize": (
                    not question["answerable"]
                    and setting["top_k"] == 3
                    and not setting["rewrite_query"]
                ),
            }
            response = rag_client.request(
                "POST",
                dataset["api_contract"]["rag_retrieve_path"],
                payload,
                headers=headers,
            )
            body = _response_body(response)
            body = body if isinstance(body, dict) else {}
            chunks = body.get("chunks")
            chunks = chunks if isinstance(chunks, list) else []
            chunk_text = "\n".join(
                str(chunk.get("content", ""))
                for chunk in chunks
                if isinstance(chunk, dict)
            ).casefold()
            chunk_sources = [
                str(chunk.get("source", "")).casefold()
                for chunk in chunks
                if isinstance(chunk, dict)
            ]
            if question["answerable"]:
                expected_source = question["expected_source_contains"].casefold()
                source_hit = any(expected_source in source for source in chunk_sources)
                terms_hit = all(
                    term.casefold() in chunk_text
                    for term in question["required_terms"]
                )
                hit = source_hit and terms_hit and _is_success(response)
                no_relevant_result = False
            else:
                answer_terms = [term.casefold() for term in question["answer_terms"]]
                summary = str(body.get("summary", "")).casefold()
                no_relevant_result = not any(
                    term in chunk_text or term in summary for term in answer_terms
                )
                hit = no_relevant_result and _is_success(response)
            results.append(
                {
                    "question_id": question["id"],
                    "query": question["query"],
                    "setting": setting,
                    "expected_source_contains": question["expected_source_contains"],
                    "expected_answerable": question["answerable"],
                    "hit_at_k": hit,
                    "no_relevant_result_correct": (
                        no_relevant_result if not question["answerable"] else None
                    ),
                    "response": response,
                    "retrieved_chunks": chunks,
                    "summary": body.get("summary"),
                    "rewritten_query": body.get("rewritten_query"),
                }
            )
            if not _is_success(response):
                return {"results": results, "settings_summary": [], "stopped_on_error": response}

    settings_summary = []
    for setting in dataset["retrieval"]["settings"]:
        subset = [
            row
            for row in results
            if row["setting"] == setting
        ]
        answerable = [row for row in subset if row["expected_answerable"]]
        no_answer = [row for row in subset if not row["expected_answerable"]]
        settings_summary.append(
            {
                "setting": setting,
                "hit_at_k": (
                    round(sum(row["hit_at_k"] for row in answerable) / len(answerable), 4)
                    if answerable
                    else None
                ),
                "no_answer_correct": (
                    round(
                        sum(row["no_relevant_result_correct"] for row in no_answer)
                        / len(no_answer),
                        4,
                    )
                    if no_answer
                    else None
                ),
                "answerable_questions": len(answerable),
                "no_answer_questions": len(no_answer),
            }
        )
    best_setting = None
    if settings_summary:
        best_setting = max(
            settings_summary,
            key=lambda row: (
                row["hit_at_k"] if row["hit_at_k"] is not None else -1,
                row["no_answer_correct"] if row["no_answer_correct"] is not None else -1,
            ),
        )
        best_setting = {
            **best_setting,
            "selection_reason": (
                "Highest hit_at_k; no-answer correctness is the tie-breaker."
            ),
        }
    return {
        "results": results,
        "settings_summary": settings_summary,
        "best_setting": best_setting,
        "stopped_on_error": None,
    }


def validate_dataset(dataset: dict[str, Any]) -> list[str]:
    errors = []
    if not dataset.get("base_url") or not dataset.get("rag_base_url"):
        errors.append("Dataset must define both the backend and standalone RAG base URLs.")
    scenarios = dataset["simulator"]["scenarios"]
    if len(scenarios) < 3:
        errors.append("Simulator dataset requires at least three scenarios.")
    required_variants = {"empathetic_helpful", "dismissive_unhelpful"}
    for scenario in scenarios:
        if len(scenario["personas"]) < 2:
            errors.append(f"{scenario['id']} needs at least two personas.")
        if set(scenario["agent_replies"]) != required_variants:
            errors.append(f"{scenario['id']} must define both scripted agent styles.")
        if any(
            len(replies) < dataset["simulator"]["minimum_employee_turns"]
            for replies in scenario["agent_replies"].values()
        ):
            errors.append(f"{scenario['id']} has a scripted reply list that is too short.")
    agent_cycle = dataset.get("agent_cycle", {})
    cycle_sessions = agent_cycle.get("sessions", [])
    customer_turns = agent_cycle.get("customer_turns_per_session", 0)
    if len(cycle_sessions) != 3:
        errors.append("Agent-cycle dataset must define exactly three sessions.")
    if customer_turns != 10:
        errors.append("Each agent-cycle session must contain exactly ten customer turns.")
    scenario_by_id = {scenario["id"]: scenario for scenario in scenarios}
    for session in cycle_sessions:
        scenario = scenario_by_id.get(session.get("scenario_id"))
        if scenario is None:
            errors.append(f"Unknown agent-cycle scenario: {session.get('scenario_id')}.")
            continue
        if session.get("persona") not in scenario["personas"]:
            errors.append(
                f"Agent-cycle persona {session.get('persona')} is not defined for "
                f"{scenario['id']}."
            )
        variant = session.get("script_variant")
        replies = scenario["agent_replies"].get(variant, [])
        if len(replies) < customer_turns - 1:
            errors.append(
                f"{scenario['id']} needs at least {customer_turns - 1} replies "
                "for its agent-cycle script."
            )
    if len({session.get("scenario_id") for session in cycle_sessions}) != len(cycle_sessions):
        errors.append("Agent-cycle sessions must cover distinct scenarios.")
    sentiment_cases = dataset["sentiment_intent"]["cases"]
    if len(sentiment_cases) < 30:
        errors.append("Sentiment/intent dataset requires at least 30 messages.")
    required_intents = {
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
    }
    required_emotions = {"calm", "confused", "worried", "frustrated", "angry", "satisfied"}
    present_intents = {case["expected"]["intent"] for case in sentiment_cases}
    present_emotions = {case["expected"]["emotion"] for case in sentiment_cases}
    if missing := required_intents - present_intents:
        errors.append(f"Sentiment dataset missing intents: {', '.join(sorted(missing))}.")
    if missing := required_emotions - present_emotions:
        errors.append(f"Sentiment dataset missing emotions: {', '.join(sorted(missing))}.")
    questions = dataset["retrieval"]["questions"]
    if len(questions) < 30:
        errors.append("Retrieval dataset requires at least 30 questions.")
    if sum(bool(question.get("vague_context")) for question in questions) < 5:
        errors.append("Retrieval dataset requires at least five contextual vague questions.")
    if sum(not question["answerable"] for question in questions) < 3:
        errors.append("Retrieval dataset requires at least three unanswerable questions.")
    if len({setting["top_k"] for setting in dataset["retrieval"]["settings"]}) < 2:
        errors.append("Retrieval settings must compare at least two top_k values.")
    if not 1 <= dataset.get("requests_per_minute", 0) <= 2:
        errors.append("The outbound request limit must be between 1 and 2 per minute.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--base-url", help="Overrides the dataset's FastAPI backend URL.")
    parser.add_argument("--requests-per-minute", type=int)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    with args.dataset.open(encoding="utf-8") as file:
        dataset = json.load(file)
    errors = validate_dataset(dataset)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    if args.validate_only:
        print(
            f"Dataset valid: {len(dataset['agent_cycle']['sessions'])} agent-cycle sessions, "
            f"{dataset['agent_cycle']['customer_turns_per_session']} customer turns/session, "
            f"{len(dataset['sentiment_intent']['cases'])} sentiment cases, "
            f"{len(dataset['retrieval']['questions'])} retrieval questions."
        )
        return 0

    base_url = (args.base_url or dataset["base_url"]).rstrip("/")
    requests_per_minute = (
        args.requests_per_minute
        if args.requests_per_minute is not None
        else dataset["requests_per_minute"]
    )
    if not 1 <= requests_per_minute <= 2:
        parser.error("--requests-per-minute must be between 1 and 2")
    request_log: list[dict[str, Any]] = []
    rate_limiter = RequestRateLimiter(requests_per_minute)
    report: dict[str, Any] = {
        "run_id": datetime.now(timezone.utc).isoformat(),
        "base_url": base_url,
        "dataset_path": str(args.dataset),
        "status": "running",
        "request_rate_limit": {
            "requests_per_minute": requests_per_minute,
            "minimum_start_interval_seconds": round(rate_limiter.interval, 2),
        },
        "review_status": {
            "simulator": "pending_two_independent_team_reviews",
            "sentiment_intent": "pending_two_independent_team_labels_and_adjudication",
        },
        "request_log": request_log,
        "agent_cycle": {
            "status": "not_started",
            "required_sessions": len(dataset["agent_cycle"]["sessions"]),
            "required_customer_turns_per_session": dataset["agent_cycle"]["customer_turns_per_session"],
            "sessions": [],
            "reviewers": dataset["agent_cycle"]["reviewers"],
        },
    }
    _write_report(args.output, report)

    def checkpoint() -> None:
        _write_report(args.output, report)

    client = ApiClient(base_url, args.timeout, request_log, rate_limiter, checkpoint)
    probe = client.request("GET", "/api")
    report["api_probe"] = {
        key: probe.get(key)
        for key in ("method", "url", "status_code", "duration_ms", "error")
    }
    if not _is_success(probe):
        report["status"] = "blocked_backend_unavailable"
        report["agent_cycle"]["status"] = "not_run"
    else:
        report["knowledge_document_inventory"] = client.request(
            "GET", "/api/knowledge/documents"
        )
        report["agent_cycle"]["status"] = "running"
        sessions = report["agent_cycle"]["sessions"]
        _run_agent_cycles(client, dataset, sessions)
        expected_turns = dataset["agent_cycle"]["customer_turns_per_session"]
        completed_sessions = [
            session for session in sessions if session.get("status") == "completed"
        ]
        complete_run = (
            len(sessions) == report["agent_cycle"]["required_sessions"]
            and len(completed_sessions) == report["agent_cycle"]["required_sessions"]
        )
        progression_passed = all(
            session.get("progression_check", {}).get("passed", False)
            for session in completed_sessions
        )
        report["agent_cycle"].update(
            status="completed" if complete_run else "incomplete",
            completed_sessions=len(completed_sessions),
            customer_turns_captured=sum(len(session.get("turns", [])) for session in sessions),
            turns_with_all_agent_outputs=sum(
                turn.get("agents_complete", False)
                for session in sessions
                for turn in session.get("turns", [])
            ),
            expected_total_customer_turns=expected_turns * len(sessions),
            progression_checks_passed=sum(
                session.get("progression_check", {}).get("passed", False)
                for session in completed_sessions
            ),
            progression_checks_total=len(completed_sessions),
        )
        if not complete_run:
            report["status"] = "incomplete_api_or_agent_error"
        elif not progression_passed:
            report["status"] = "completed_with_progression_failures"
        else:
            report["status"] = "completed"

    _write_report(args.output, report)
    print(f"Report written to {args.output}")
    print(f"Status: {report['status']}")
    print(f"HTTP exchanges captured: {len(client.requests)}")
    return 0 if report["status"] in {
        "completed",
        "completed_with_progression_failures",
    } else 1


if __name__ == "__main__":
    raise SystemExit(main())
