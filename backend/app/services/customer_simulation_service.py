"""Service layer orchestrating Customer Simulation Agent sessions, profiles, and AI turns."""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException

try:
    from backend.app.config import settings
    from backend.app.llm.openai_customer_agent import (
        CustomerAgentError,
        OpenAICustomerAgent,
        is_openai_configured,
    )
    from backend.app.schemas.customer_simulation import (
        CustomerProfileSchema,
        KBSuggestionItem,
        KBSuggestionsResponse,
        SimulationConfigResponse,
        SimulationDashboardStatsSchema,
        SimulationEvaluationSchema,
        SimulationMessageSchema,
        SimulationSessionCreate,
        SimulationSessionSchema,
        SimulationStartResponse,
        SimulationTurnResponse,
        TraineeMessageRequest,
    )
    from backend.app.services.customer_simulation_profiles import (
        DIFFICULTIES,
        PERSONALITIES,
        PERSONALITY_MAP,
        SCENARIO_MAP,
        SCENARIOS,
        generate_customer_profile,
    )
    from backend.app.services.rag_client import RAGServiceClient
    from backend.app.supabase_client import KnowledgeRepository, ProductRepository
    from backend.app.supabase_client.simulation_repo import SimulationRepository
except ImportError:
    from app.config import settings
    from app.llm.openai_customer_agent import (
        CustomerAgentError,
        OpenAICustomerAgent,
        is_openai_configured,
    )
    from app.schemas.customer_simulation import (
        CustomerProfileSchema,
        KBSuggestionItem,
        KBSuggestionsResponse,
        SimulationConfigResponse,
        SimulationDashboardStatsSchema,
        SimulationEvaluationSchema,
        SimulationMessageSchema,
        SimulationSessionCreate,
        SimulationSessionSchema,
        SimulationStartResponse,
        SimulationTurnResponse,
        TraineeMessageRequest,
    )
    from app.services.customer_simulation_profiles import (
        DIFFICULTIES,
        PERSONALITIES,
        PERSONALITY_MAP,
        SCENARIO_MAP,
        SCENARIOS,
        generate_customer_profile,
    )
    from app.services.rag_client import RAGServiceClient
    from app.supabase_client import KnowledgeRepository, ProductRepository
    from app.supabase_client.simulation_repo import SimulationRepository

logger = logging.getLogger("backend.app.services.customer_simulation_service")


class CustomerSimulationService:
    """Coordinates Customer Simulation profiles, sessions, OpenAI turns, and persistence."""

    def __init__(
        self,
        repo: Optional[SimulationRepository] = None,
        agent: Optional[OpenAICustomerAgent] = None,
        knowledge_repo: Optional[KnowledgeRepository] = None,
        product_repo: Optional[ProductRepository] = None,
        rag_client: Optional[RAGServiceClient] = None,
    ):
        self.repo = repo or SimulationRepository()
        self.agent = agent or OpenAICustomerAgent()
        self.knowledge_repo = knowledge_repo or KnowledgeRepository()
        self.product_repo = product_repo or ProductRepository()
        self.rag_client = rag_client or RAGServiceClient(timeout=2.0)

    def get_config(self) -> SimulationConfigResponse:
        openai_ready = is_openai_configured()
        return SimulationConfigResponse(
            scenarios=SCENARIOS,
            personalities=PERSONALITIES,
            difficulties=DIFFICULTIES,
            openai_configured=openai_ready,
            openai_model=settings.openai_model,
            active_mode="openai" if openai_ready else "demo",
            demo_notice=(
                None
                if openai_ready
                else "OPENAI_API_KEY is not configured. Running in clearly labelled Demo Mode."
            ),
        )

    def create_session(
        self,
        payload: SimulationSessionCreate,
        user_id: str = "default-trainee",
    ) -> SimulationSessionSchema:
        scenario = SCENARIO_MAP[payload.scenario_key]
        personality = PERSONALITY_MAP[payload.personality]
        openai_ready = is_openai_configured()
        if not openai_ready and not payload.allow_demo_mode:
            raise HTTPException(
                status_code=503,
                detail="OPENAI_API_KEY is not configured and demo mode was disabled.",
            )

        profile_dict = generate_customer_profile(
            scenario_key=payload.scenario_key,
            personality=payload.personality,
            difficulty=payload.difficulty,
            product_name=payload.product_name,
            user_id=user_id,
        )
        saved_profile = self.repo.create_profile(profile_dict)

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        sim_record = {
            "simulation_id": f"SIM-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}",
            "user_id": user_id,
            "profile_id": saved_profile["profile_id"],
            "scenario_key": scenario.key,
            "scenario_title": scenario.title,
            "scenario_details": {
                "category": scenario.category,
                "summary": scenario.summary,
                "product_name": saved_profile["product_name"],
            },
            "personality": payload.personality,
            "difficulty": payload.difficulty,
            "current_emotion": personality.initial_emotion,
            "emotion_score": personality.base_emotion_score,
            "revealed_stage": 0,
            "status": "created",
            "llm_mode": "openai" if openai_ready else "demo",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        saved_sim = self.repo.create_simulation(sim_record)
        return self._build_session_schema(saved_sim, saved_profile, [])

    def start_simulation(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> SimulationStartResponse:
        session = self._require_session(simulation_id, user_id)
        profile = self._require_profile(session["profile_id"], user_id)
        existing_messages = self.repo.list_messages(simulation_id, user_id=user_id)

        if existing_messages:
            if session["status"] != "active":
                session = self.repo.update_simulation(
                    simulation_id,
                    {"status": "active", "ended_at": None},
                    user_id=user_id,
                ) or session
            opening_msg = SimulationMessageSchema(**existing_messages[0])
            notice = (
                "Demo Mode active: OPENAI_API_KEY is not configured."
                if session.get("llm_mode") == "demo"
                else None
            )
            return SimulationStartResponse(
                session=self._build_session_schema(session, profile, existing_messages),
                opening_message=opening_msg,
                llm_mode=session.get("llm_mode", "demo"),
                notice=notice,
            )

        try:
            turn = self.agent.generate_turn(
                session=session,
                profile=profile,
                history=[],
                is_opening=True,
                allow_demo_mode=True,
            )
        except CustomerAgentError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from exc

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        updated_session = self.repo.update_simulation(
            simulation_id,
            {
                "status": "active",
                "started_at": now_iso,
                "ended_at": None,
                "current_emotion": turn.emotion_state,
                "emotion_score": turn.emotion_score,
                "revealed_stage": turn.revealed_stage,
                "llm_mode": turn.llm_mode,
            },
            user_id=user_id,
        ) or session

        opening_record = self.repo.add_message(
            simulation_id=simulation_id,
            user_id=user_id,
            sender="customer",
            message_text=turn.reply_text,
            emotion_state=turn.emotion_state,
            revealed_clue=turn.revealed_clue,
            model_used=turn.model_used,
        )
        all_msgs = self.repo.list_messages(simulation_id, user_id=user_id)
        notice = (
            "Demo Mode active: OPENAI_API_KEY is not configured."
            if turn.llm_mode == "demo"
            else None
        )
        return SimulationStartResponse(
            session=self._build_session_schema(updated_session, profile, all_msgs),
            opening_message=SimulationMessageSchema(**opening_record),
            llm_mode=turn.llm_mode,
            notice=notice,
        )

    def send_trainee_message(
        self,
        simulation_id: str,
        payload: TraineeMessageRequest,
        user_id: str = "default-trainee",
    ) -> SimulationTurnResponse:
        session = self._require_session(simulation_id, user_id)
        if session["status"] == "completed":
            raise HTTPException(
                status_code=409,
                detail="Simulation is already completed. Click 'Continue Simulation' to resume first.",
            )
        if session["status"] == "created":
            raise HTTPException(
                status_code=409,
                detail="Simulation has not been started yet. Click 'Start Simulation' first.",
            )

        profile = self._require_profile(session["profile_id"], user_id)
        history = self.repo.list_messages(simulation_id, user_id=user_id)
        previous_emotion = session.get("current_emotion", "neutral")

        prospective_history = list(history) + [
            {
                "sender": "trainee",
                "message_text": payload.message_text,
            }
        ]

        try:
            turn = self.agent.generate_turn(
                session=session,
                profile=profile,
                history=prospective_history,
                is_opening=False,
                allow_demo_mode=True,
            )
        except CustomerAgentError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from exc

        trainee_ts = datetime.now(timezone.utc)
        trainee_record = self.repo.add_message(
            simulation_id=simulation_id,
            user_id=user_id,
            sender="trainee",
            message_text=payload.message_text,
            emotion_state=previous_emotion,
            timestamp=trainee_ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        )

        # Ensure strict monotonic ordering for customer reply timestamp
        reply_ts = datetime.now(timezone.utc)
        if reply_ts <= trainee_ts:
            reply_ts_str = (
                trainee_ts.replace(microsecond=min(999999, trainee_ts.microsecond + 1000))
            ).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        else:
            reply_ts_str = reply_ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        reply_record = self.repo.add_message(
            simulation_id=simulation_id,
            user_id=user_id,
            sender="customer",
            message_text=turn.reply_text,
            emotion_state=turn.emotion_state,
            revealed_clue=turn.revealed_clue,
            model_used=turn.model_used,
            timestamp=reply_ts_str,
        )

        updated_session = self.repo.update_simulation(
            simulation_id,
            {
                "current_emotion": turn.emotion_state,
                "emotion_score": turn.emotion_score,
                "revealed_stage": turn.revealed_stage,
                "llm_mode": turn.llm_mode,
            },
            user_id=user_id,
        ) or session

        all_msgs = self.repo.list_messages(simulation_id, user_id=user_id)
        notice = (
            "Demo Mode active: OPENAI_API_KEY is not configured."
            if turn.llm_mode == "demo"
            else None
        )
        return SimulationTurnResponse(
            session=self._build_session_schema(updated_session, profile, all_msgs),
            trainee_message=SimulationMessageSchema(**trainee_record),
            customer_reply=SimulationMessageSchema(**reply_record),
            emotion_changed=(turn.emotion_state != previous_emotion),
            previous_emotion=previous_emotion,
            current_emotion=turn.emotion_state,
            llm_mode=turn.llm_mode,
            notice=notice,
        )

    def get_session(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> SimulationSessionSchema:
        session = self._require_session(simulation_id, user_id)
        profile = self._require_profile(session["profile_id"], user_id)
        messages = self.repo.list_messages(simulation_id, user_id=user_id)
        return self._build_session_schema(session, profile, messages)

    def get_messages(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> List[SimulationMessageSchema]:
        self._require_session(simulation_id, user_id)
        messages = self.repo.list_messages(simulation_id, user_id=user_id)
        return [SimulationMessageSchema(**m) for m in messages]

    def list_sessions(
        self,
        user_id: str = "default-trainee",
        limit: int = 50,
        status_filter: Optional[str] = None,
    ) -> List[SimulationSessionSchema]:
        sessions = self.repo.list_simulations(
            user_id=user_id,
            limit=limit,
            status_filter=status_filter,
        )
        result: List[SimulationSessionSchema] = []
        for s in sessions:
            profile = self.repo.get_profile(s["profile_id"], user_id=user_id)
            result.append(self._build_session_schema(s, profile, []))
        return result

    def continue_session(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> SimulationSessionSchema:
        session = self._require_session(simulation_id, user_id)
        profile = self._require_profile(session["profile_id"], user_id)
        messages = self.repo.list_messages(simulation_id, user_id=user_id)

        # If never started yet, trigger start_simulation so opening message exists
        if session["status"] == "created" and not messages:
            started = self.start_simulation(simulation_id, user_id=user_id)
            return started.session

        updated = self.repo.update_simulation(
            simulation_id,
            {"status": "active"},
            user_id=user_id,
        ) or session
        updated["ended_at"] = None
        return self._build_session_schema(updated, profile, messages)

    def end_session(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> SimulationSessionSchema:
        session = self._require_session(simulation_id, user_id)
        profile = self._require_profile(session["profile_id"], user_id)
        messages = self.repo.list_messages(simulation_id, user_id=user_id)

        try:
            evaluation = self.agent.generate_evaluation(
                session=session,
                profile=profile,
                history=messages,
                allow_demo_mode=True,
            )
        except CustomerAgentError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from exc

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        updated = self.repo.update_simulation(
            simulation_id,
            {
                "status": "completed",
                "ended_at": now_iso,
                "evaluation_report": evaluation.model_dump(),
            },
            user_id=user_id,
        ) or session
        return self._build_session_schema(updated, profile, messages)

    async def get_kb_suggestions(
        self,
        simulation_id: str,
        user_id: str = "default-trainee",
    ) -> KBSuggestionsResponse:
        session = self._require_session(simulation_id, user_id)
        profile = self._require_profile(session["profile_id"], user_id)
        messages = self.repo.list_messages(simulation_id, user_id=user_id)

        latest_customer_msg = ""
        for m in reversed(messages):
            if (m.get("sender") or "").lower() == "customer":
                latest_customer_msg = m.get("message_text") or ""
                break

        query = f"{session['scenario_title']} {profile['product_name']} {latest_customer_msg}".strip()
        rag_chunks = await self.rag_client.retrieve_relevant_information(
            query=query,
            session_id="SYSTEM",
            top_k=3,
        )
        rag_connected = len(rag_chunks) > 0

        docs = self.knowledge_repo.list_documents(limit=10)
        indexed_docs = [
            {
                "document_id": d.get("document_id", ""),
                "filename": d.get("filename", ""),
                "file_type": d.get("file_type", ""),
                "processing_status": d.get("processing_status", ""),
            }
            for d in docs
        ]

        products = self.product_repo.list_products()
        matched_product = next(
            (
                p
                for p in products
                if p.get("product_name", "").lower() in profile["product_name"].lower()
                or profile["product_name"].lower() in p.get("product_name", "").lower()
            ),
            None,
        )

        articles: List[KBSuggestionItem] = []
        for chunk in rag_chunks:
            articles.append(
                KBSuggestionItem(
                    title=str(chunk.get("title") or chunk.get("source") or "RAG Knowledge Match"),
                    source=str(chunk.get("source") or "rag_service"),
                    snippet=str(chunk.get("content") or chunk.get("snippet") or "")[:240],
                    relevance_score=min(max(float(chunk.get("score") or 0.85), 0.0), 1.0),
                )
            )

        if matched_product:
            articles.append(
                KBSuggestionItem(
                    title=f"{matched_product.get('product_name')} — Catalog Spec",
                    source=f"products/{matched_product.get('product_id')}",
                    snippet=str(matched_product.get("product_description") or ""),
                    relevance_score=0.9,
                )
            )

        scenario_playbooks = _get_scenario_playbook(
            scenario_key=session["scenario_key"],
            product_name=profile["product_name"],
            order_id=profile["order_id"],
            customer_name=profile["customer_name"],
        )

        if not articles:
            articles.append(
                KBSuggestionItem(
                    title=f"{session['scenario_title']} Standard Operating Guide",
                    source="knowledge_base/playbook",
                    snippet=scenario_playbooks["policy_note"],
                    relevance_score=0.82,
                )
            )

        return KBSuggestionsResponse(
            simulation_id=simulation_id,
            rag_connected=rag_connected,
            source_label="Live RAG + Knowledge Base" if rag_connected else "Knowledge Base Catalog & Playbook",
            indexed_documents=indexed_docs,
            articles=articles,
            suggested_replies=scenario_playbooks["replies"],
            action_checklist=scenario_playbooks["checklist"],
        )

    def get_dashboard_stats(
        self,
        user_id: str = "default-trainee",
    ) -> SimulationDashboardStatsSchema:
        sessions = self.list_sessions(user_id=user_id, limit=100)
        completed = [s for s in sessions if s.status == "completed"]
        active = [s for s in sessions if s.status == "active"]

        scored = [s for s in completed if s.evaluation_report is not None]
        scores = [s.evaluation_report.score for s in scored if s.evaluation_report]
        avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
        best_score = max(scores) if scores else 0

        recovered = sum(
            1
            for s in scored
            if s.evaluation_report and s.evaluation_report.emotion_delta > 0
        )
        recovery_rate = round((recovered / len(scored)) * 100.0, 1) if scored else 0.0

        trend = [
            {
                "simulation_id": s.simulation_id,
                "label": s.scenario_title,
                "score": s.evaluation_report.score if s.evaluation_report else 0,
                "difficulty": s.difficulty,
                "created_at": s.created_at,
            }
            for s in reversed(scored[:12])
        ]

        breakdown_map: Dict[str, Dict[str, Any]] = {}
        for s in sessions:
            entry = breakdown_map.setdefault(
                s.scenario_key,
                {
                    "scenario_key": s.scenario_key,
                    "scenario_title": s.scenario_title,
                    "count": 0,
                    "completed": 0,
                    "scores": [],
                },
            )
            entry["count"] += 1
            if s.status == "completed":
                entry["completed"] += 1
            if s.evaluation_report:
                entry["scores"].append(s.evaluation_report.score)

        breakdown = [
            {
                "scenario_key": v["scenario_key"],
                "scenario_title": v["scenario_title"],
                "count": v["count"],
                "completed": v["completed"],
                "avg_score": round(sum(v["scores"]) / len(v["scores"]), 1) if v["scores"] else None,
            }
            for v in breakdown_map.values()
        ]

        return SimulationDashboardStatsSchema(
            total_simulations=len(sessions),
            completed_simulations=len(completed),
            active_simulations=len(active),
            average_score=avg_score,
            best_score=best_score,
            emotion_recovery_rate=recovery_rate,
            score_trend=trend,
            scenario_breakdown=breakdown,
            recent_sessions=sessions[:10],
        )

    def _require_session(self, simulation_id: str, user_id: str) -> Dict[str, Any]:
        session = self.repo.get_simulation(simulation_id, user_id=user_id)
        if not session:
            raise HTTPException(
                status_code=404,
                detail=f"Simulation session '{simulation_id}' not found",
            )
        return session

    def _require_profile(self, profile_id: str, user_id: str) -> Dict[str, Any]:
        profile = self.repo.get_profile(profile_id, user_id=user_id)
        if not profile:
            raise HTTPException(
                status_code=404,
                detail=f"Customer profile '{profile_id}' not found",
            )
        return profile

    def _build_session_schema(
        self,
        session: Dict[str, Any],
        profile: Optional[Dict[str, Any]],
        messages: List[Dict[str, Any]],
    ) -> SimulationSessionSchema:
        profile_schema = CustomerProfileSchema(**profile) if profile else None
        msg_schemas = [SimulationMessageSchema(**m) for m in messages]
        raw_eval = session.get("evaluation_report")
        eval_schema = SimulationEvaluationSchema(**raw_eval) if isinstance(raw_eval, dict) else None
        return SimulationSessionSchema(
            **{
                **session,
                "evaluation_report": eval_schema,
                "profile": profile_schema,
                "messages": msg_schemas,
            }
        )


def _get_scenario_playbook(
    scenario_key: str,
    product_name: str,
    order_id: str,
    customer_name: str,
) -> Dict[str, Any]:
    playbooks: Dict[str, Dict[str, Any]] = {
        "damaged_product": {
            "policy_note": f"DOA / physical damage on {product_name} qualifies for prepaid return label and 48-hour express replacement.",
            "checklist": [
                "Apologize sincerely for the damaged unboxing experience.",
                "Ask about outer box condition and offer photo upload for instant RMA.",
                "Confirm shipping address and dispatch express replacement within 2 business days.",
            ],
            "replies": [
                f"I'm really sorry your {product_name} arrived damaged, {customer_name}. I can set up an immediate express replacement for order {order_id}—could you let me know if the outer shipping box was also crushed?",
                "You won't have to pay return shipping. Once I verify your serial/photos, I'll email a prepaid return label and dispatch your replacement within 24 hours.",
            ],
        },
        "delayed_refund": {
            "policy_note": "Standard refunds post in 3-5 business days after warehouse scan; escalate if >7 business days.",
            "checklist": [
                "Acknowledge the frustration of waiting past the promised window.",
                "Verify return tracking scan date and original payment method last 4 digits.",
                "Issue immediate finance trace / manual credit note with transaction reference.",
            ],
            "replies": [
                f"I apologize for the delay on your refund for order {order_id}, {customer_name}. Let me check the warehouse inspection scan and confirm which card was used so I can escalate this immediately.",
                "I've flagged your return for priority credit release—refunds post to your card within 2–3 business days and I'll email your credit receipt right away.",
            ],
        },
        "repeated_login_failure": {
            "policy_note": "Clear temporary 30-min lockout, verify current email alias vs autofill, and re-sync MFA token.",
            "checklist": [
                "Reassure the customer before their deadline and avoid technical jargon.",
                "Confirm whether their login email alias changed or browser autofill is outdated.",
                "Reset lockout counter and send a fresh single-use sign-in/MFA sync link.",
            ],
            "replies": [
                f"I understand how stressful a lockout is, {customer_name}. Let's get you signed back into {product_name} right away—could you check if your email username changed recently or if autofill is entering an older address?",
                "I can clear the temporary security lock on your account and walk you through refreshing your 2FA session step by step.",
            ],
        },
        "payment_failure": {
            "policy_note": "Pending authorizations auto-drop in 2-5 business days; verify billing ZIP / 3DS prompt before retrying.",
            "checklist": [
                "Clarify the difference between temporary pending holds and settled charges.",
                "Verify updated billing ZIP code and 3D Secure bank verification.",
                "Send a secure single checkout link once billing details match.",
            ],
            "replies": [
                f"I completely understand your concern seeing duplicate pending charges on order {order_id}, {customer_name}. Pending holds are temporary and release automatically—did your card's billing ZIP change recently?",
                "Let's verify your billing address first so you aren't charged twice, and I'll clear the past-due invoice status as soon as the single payment confirms.",
            ],
        },
        "order_cancellation": {
            "policy_note": "Orders in 'Preparing for shipment' can be cancelled free of charge with instant voucher restoration.",
            "checklist": [
                "Check fulfillment status immediately before carrier pickup.",
                "Confirm whether promotional vouchers/credits will be restored.",
                "Provide cancellation confirmation ID and refund timeline.",
            ],
            "replies": [
                f"I'd be happy to help cancel order {order_id} right away, {customer_name}. Since it was placed recently, let me check if it's still in 'Preparing for shipment' so we can stop dispatch with zero fee.",
                "Your order is cancelled and your promotional voucher will be restored to your account within 15 minutes—I'm emailing confirmation now.",
            ],
        },
        "delivery_delay": {
            "policy_note": "Express shipments >48h overdue qualify for shipping fee refund plus carrier trace or replacement.",
            "checklist": [
                "Acknowledge the missed deadline and urgency (e.g. upcoming event).",
                "Refund express shipping surcharge proactively.",
                "Open a priority carrier trace or overnight replacement if needed.",
            ],
            "replies": [
                f"I sincerely apologize that your express order {order_id} is overdue, {customer_name}. I'm refunding your express shipping fee today and checking the carrier scan right now—when do you need the {product_name} by?",
                "Since tracking stalled in transit, I can dispatch an overnight backup unit today so you receive it in time.",
            ],
        },
        "wrong_product_received": {
            "policy_note": "Warehouse mis-picks receive immediate cross-shipment of correct SKU and printerless QR return option.",
            "checklist": [
                "Apologize for the warehouse mix-up and verify packing slip details.",
                "Ship the correct SKU immediately without waiting for return arrival.",
                "Offer printerless QR drop-off or courier pickup for the wrong item.",
            ],
            "replies": [
                f"I'm very sorry we shipped the wrong item on order {order_id}, {customer_name}. Could you share the packing slip details inside the box so I can flag the warehouse mix-up and ship your {product_name} immediately?",
                "You don't need a printer—I'll email a QR code return pass and dispatch your correct item via expedited shipping today.",
            ],
        },
        "product_not_working": {
            "policy_note": "Interrupted firmware updates (amber blink / E-402) recover via 15s hard reset or instant warranty swap.",
            "checklist": [
                "Acknowledge prior troubleshooting so customer doesn't repeat basic steps.",
                "Ask for exact LED blink pattern or error code shown.",
                "Provide targeted recovery step or immediate warranty replacement.",
            ],
            "replies": [
                f"I hear how frustrating it is when {product_name} stops responding right after an update, {customer_name}. Since you already charged and restarted it, what LED color or error code appears when you press power?",
                "If the firmware recovery reset doesn't clear Error E-402 within 2 minutes, I'll issue an immediate warranty replacement on order {order_id}.",
            ],
        },
    }
    return playbooks.get(
        scenario_key,
        {
            "policy_note": f"Verify order {order_id}, validate customer concern, and offer clear next steps.",
            "checklist": [
                "Acknowledge the customer's frustration empathetically.",
                "Verify customer ID and order details.",
                "Provide a concrete resolution with clear SLA.",
            ],
            "replies": [
                f"I understand your concern regarding {product_name}, {customer_name}. Let me review order {order_id} right away and get this resolved for you.",
            ],
        },
    )
