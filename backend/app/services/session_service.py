import asyncio
import json
import re
from typing import List, Optional
from fastapi import HTTPException

try:
    from backend.app.schemas.session import SessionCreate, SessionResponse, SessionUpdate
    from backend.app.supabase_client import SessionRepository, MessageRepository
    from backend.app.llm.llm_service import LiveLLMService
    from backend.app.llm.simulator import CustomerSimulator
    from backend.app.services.turn_service import TurnService
except ImportError:
    from app.schemas.session import SessionCreate, SessionResponse, SessionUpdate
    from app.supabase_client import SessionRepository, MessageRepository
    from app.llm.llm_service import LiveLLMService
    from app.llm.simulator import CustomerSimulator
    from app.services.turn_service import TurnService

class SessionService:
    def __init__(
        self,
        session_repo: Optional[SessionRepository] = None,
        message_repo: Optional[MessageRepository] = None,
        llm_service: Optional[LiveLLMService] = None,
        simulator: Optional[CustomerSimulator] = None,
        turn_service: Optional[TurnService] = None,
    ):
        self.session_repo = session_repo or SessionRepository()
        self.message_repo = message_repo or MessageRepository()
        self.llm_service = llm_service or LiveLLMService()
        self.simulator = simulator or CustomerSimulator(self.llm_service)
        self.turn_service = turn_service or TurnService(
            llm_service=self.llm_service,
            message_repo=self.message_repo,
            session_repo=self.session_repo,
        )

    async def create_session(self, data: SessionCreate) -> SessionResponse:
        simulation = None
        if data.interaction_mode == "simulator":
            try:
                simulation = await asyncio.to_thread(
                    self.simulator.generate_turn,
                    data,
                    [],
                    "",
                    1,
                )
            except RuntimeError as e:
                raise HTTPException(status_code=503, detail=str(e)) from e

        session_dict = self.session_repo.create_session(data)
        session_id = session_dict["session_id"]
        initial_turn = None

        if simulation:
            initial_message = self.message_repo.create_message(
                session_id=session_id,
                sender="customer",
                message_text=simulation.customer_message,
            )
            try:
                initial_turn = await self.turn_service.process_customer_turn(
                    session=session_dict,
                    customer_message=initial_message,
                    history=[initial_message],
                    customer_simulation=simulation,
                )
            except Exception as e:
                raise HTTPException(
                    status_code=503,
                    detail="Initial customer turn analysis or knowledge retrieval failed",
                ) from e
        elif data.interaction_mode == "manual":
            initial_message = self.message_repo.create_message(
                session_id=session_id,
                sender="customer",
                message_text=data.customer_scenario,
            )
            initial_turn = await self._analyze_initial_message(session_dict, initial_message)
        elif data.interaction_mode == "replay":
            replay_messages = self._parse_replay_transcript(data.replay_transcript or "")
            if not replay_messages:
                replay_messages = [("customer", data.customer_scenario)]
            history = []
            for sender, text in replay_messages:
                record = self.message_repo.create_message(
                    session_id=session_id,
                    sender=sender,
                    message_text=text,
                )
                history.append(record)
                if sender == "customer":
                    initial_turn = await self._analyze_initial_message(
                        session_dict,
                        record,
                        history,
                    )

        return SessionResponse(**session_dict, initial_turn=initial_turn)

    async def _analyze_initial_message(self, session: dict, message: dict, history=None):
        try:
            return await self.turn_service.process_customer_turn(
                session=session,
                customer_message=message,
                history=history or [message],
            )
        except Exception as e:
            raise HTTPException(
                status_code=503,
                detail="Initial customer turn analysis or knowledge retrieval failed",
            ) from e

    @staticmethod
    def _parse_replay_transcript(transcript: str) -> List[tuple[str, str]]:
        transcript = transcript.strip()
        if not transcript:
            return []
        try:
            payload = json.loads(transcript)
        except json.JSONDecodeError:
            payload = None

        if payload is not None:
            messages = payload.get("messages", []) if isinstance(payload, dict) else payload
            parsed = []
            if isinstance(messages, list):
                for item in messages:
                    if not isinstance(item, dict):
                        continue
                    role = str(item.get("sender") or item.get("role") or "").lower()
                    text = item.get("message_text") or item.get("text") or item.get("content")
                    sender = "customer" if role in {"customer", "user"} else "employee"
                    if text and role in {"customer", "user", "employee", "agent", "assistant", "support"}:
                        parsed.append((sender, str(text).strip()))
            if parsed:
                return parsed

        parsed = []
        current_sender = None
        current_lines: List[str] = []
        role_pattern = re.compile(r"^\s*(customer|employee|agent|assistant|support)\s*:\s*(.*)$", re.I)
        for line in transcript.splitlines():
            match = role_pattern.match(line)
            if match:
                if current_sender and current_lines:
                    parsed.append((current_sender, "\n".join(current_lines).strip()))
                role = match.group(1).lower()
                current_sender = "customer" if role == "customer" else "employee"
                current_lines = [match.group(2)] if match.group(2) else []
            elif current_sender:
                current_lines.append(line)
        if current_sender and current_lines:
            parsed.append((current_sender, "\n".join(current_lines).strip()))
        parsed = [(sender, text) for sender, text in parsed if text]
        return parsed or [("customer", transcript)]

    def list_sessions(self, limit: int = 100) -> List[SessionResponse]:
        sessions = self.session_repo.list_sessions(limit=limit)
        return [SessionResponse(**s) for s in sessions]

    async def get_session(self, session_id: str) -> SessionResponse:
        session = self.session_repo.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")

        return SessionResponse(**session)

    def update_session(self, session_id: str, updates: SessionUpdate) -> SessionResponse:
        current = self.session_repo.get_session(session_id)
        if not current:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        if current.get("status") != "active" and updates.status == "active":
            raise HTTPException(status_code=409, detail="A completed session cannot be reopened")
        updated = self.session_repo.update_session(session_id, updates)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        return SessionResponse(**updated)

    def end_session(self, session_id: str) -> SessionResponse:
        session = self.session_repo.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        if session.get("status") == "completed":
            return SessionResponse(**session)
        if session.get("status") != "active":
            raise HTTPException(status_code=409, detail="Only active sessions can be ended")

        updated = self.session_repo.update_session(session_id, {"status": "completed"})
        if not updated:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        return SessionResponse(**updated)
