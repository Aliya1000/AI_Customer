"""Supabase repository layer for Customer Simulation Agent module."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

try:
    from backend.app.supabase_client.client import get_supabase_client
except ImportError:
    from app.supabase_client.client import get_supabase_client


class SimulationRepository:
    """CRUD operations for customer_profiles, simulation_sessions, and simulation_messages."""

    def __init__(self, client: Optional[Any] = None):
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    def create_profile(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        record = dict(profile)
        if not record.get("profile_id"):
            record["profile_id"] = f"PRF-{uuid.uuid4().hex[:10].upper()}"
        if not record.get("created_at"):
            record["created_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = self.client.table("customer_profiles").insert(record).execute()
        return res.data[0] if res.data else record

    def get_profile(self, profile_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        query = (
            self.client.table("customer_profiles")
            .select("*")
            .eq("profile_id", profile_id)
        )
        if user_id:
            query = query.eq("user_id", user_id)
        res = query.execute()
        return res.data[0] if res.data else None

    def create_simulation(self, session: Dict[str, Any]) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        record = dict(session)
        if not record.get("simulation_id"):
            year = datetime.now(timezone.utc).year
            record["simulation_id"] = f"SIM-{year}-{uuid.uuid4().hex[:6].upper()}"
        record.setdefault("status", "created")
        record.setdefault("created_at", now_iso)
        record.setdefault("updated_at", now_iso)
        res = self.client.table("simulation_sessions").insert(record).execute()
        return res.data[0] if res.data else record

    def get_simulation(self, simulation_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        query = (
            self.client.table("simulation_sessions")
            .select("*")
            .eq("simulation_id", simulation_id)
        )
        if user_id:
            query = query.eq("user_id", user_id)
        res = query.execute()
        return res.data[0] if res.data else None

    def list_simulations(
        self,
        user_id: str,
        limit: int = 50,
        status_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = (
            self.client.table("simulation_sessions")
            .select("*")
            .eq("user_id", user_id)
        )
        if status_filter:
            query = query.eq("status", status_filter)
        res = query.order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    def update_simulation(
        self,
        simulation_id: str,
        updates: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        payload = {k: v for k, v in updates.items() if v is not None}
        payload["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        query = (
            self.client.table("simulation_sessions")
            .update(payload)
            .eq("simulation_id", simulation_id)
        )
        if user_id:
            query = query.eq("user_id", user_id)
        res = query.execute()
        return res.data[0] if res.data else None

    def add_message(
        self,
        simulation_id: str,
        user_id: str,
        sender: str,
        message_text: str,
        emotion_state: Optional[str] = None,
        revealed_clue: Optional[str] = None,
        model_used: Optional[str] = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        ts_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        record = {
            "message_id": f"SMSG-{ts_ms}-{uuid.uuid4().hex[:5].upper()}",
            "simulation_id": simulation_id,
            "user_id": user_id,
            "sender": sender,
            "message_text": message_text,
            "emotion_state": emotion_state,
            "revealed_clue": revealed_clue,
            "model_used": model_used,
            "timestamp": timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        }
        res = self.client.table("simulation_messages").insert(record).execute()
        return res.data[0] if res.data else record

    def list_messages(self, simulation_id: str, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query = (
            self.client.table("simulation_messages")
            .select("*")
            .eq("simulation_id", simulation_id)
        )
        if user_id:
            query = query.eq("user_id", user_id)
        res = query.order("timestamp", desc=False).execute()
        messages = res.data or []
        messages.sort(key=lambda m: (m.get("timestamp") or "", m.get("message_id") or ""))
        return messages


simulation_repo = SimulationRepository()
